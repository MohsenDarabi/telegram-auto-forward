import os
import hashlib
import zipfile
import shutil
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from telethon import TelegramClient
from ..core.config import settings
from ..db.models import UploadedFile, BackupJob, engine
from sqlmodel import Session, select
import asyncio
from datetime import datetime

# Limit to 1900 MB to be extra safe (well under 2GB limit including overhead)
CHUNK_SIZE = 1900 * 1024 * 1024
ZIP_READ_CHUNK = 1024 * 1024

class BackupService:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.stop_requested = False
        self.progress = {
            "current_file": "", 
            "status": "idle", 
            "current_task": "", 
            "task_progress": 0,
            "task_current_bytes": 0,
            "task_total_bytes": 0,
            "active_job_id": None,
            "last_error": None
        }

    def stop_scan(self):
        self.stop_requested = True

    def _generate_key(self, password: str) -> bytes:
        return hashlib.sha256(password.encode()).digest()

    async def _get_file_hash(self, file_path: str):
        self.progress["current_task"] = "Hashing (Checking for changes)"
        self.progress["task_progress"] = 0
        file_size = os.path.getsize(file_path)
        self.progress["task_total_bytes"] = file_size
        
        sha256_hash = hashlib.sha256()
        bytes_read = 0
        with open(file_path, "rb") as f:
            while True:
                if self.stop_requested: return None
                chunk = f.read(1024 * 1024)
                if not chunk: break
                sha256_hash.update(chunk)
                bytes_read += len(chunk)
                self.progress["task_current_bytes"] = bytes_read
                self.progress["task_progress"] = int((bytes_read / file_size) * 100)
                if bytes_read % (100 * 1024 * 1024) == 0: # Yield every 100MB
                    await asyncio.sleep(0.001)
        return sha256_hash.hexdigest()

    async def _get_folder_hash(self, folder_path: str):
        self.progress["current_task"] = "Hashing Folder"
        self.progress["task_progress"] = 0
        self.progress["task_current_bytes"] = 0
        total_bytes = 0
        for root, _, files in os.walk(folder_path):
            for name in files:
                try:
                    total_bytes += os.path.getsize(os.path.join(root, name))
                except FileNotFoundError:
                    continue
        self.progress["task_total_bytes"] = total_bytes

        sha256_hash = hashlib.sha256()
        bytes_read = 0
        for root, _, files in os.walk(folder_path):
            files.sort()
            for name in files:
                if self.stop_requested:
                    return None
                file_path = os.path.join(root, name)
                if not os.path.isfile(file_path):
                    continue
                rel_path = os.path.relpath(file_path, folder_path).encode()
                sha256_hash.update(rel_path)
                try:
                    with open(file_path, "rb") as f:
                        while True:
                            chunk = f.read(ZIP_READ_CHUNK)
                            if not chunk:
                                break
                            sha256_hash.update(chunk)
                            bytes_read += len(chunk)
                            self.progress["task_current_bytes"] = bytes_read
                            if total_bytes > 0:
                                self.progress["task_progress"] = int((bytes_read / total_bytes) * 100)
                            if bytes_read % (100 * 1024 * 1024) == 0:
                                await asyncio.sleep(0.001)
                except FileNotFoundError:
                    continue
        return sha256_hash.hexdigest()

    async def compress_file(self, file_path: str, temp_dir: str):
        self.progress["current_task"] = "Compressing (Zipping)"
        self.progress["task_progress"] = 0
        file_size = os.path.getsize(file_path)
        self.progress["task_total_bytes"] = file_size
        self.progress["task_current_bytes"] = 0
        
        file_name = os.path.basename(file_path)
        zip_path = os.path.join(temp_dir, f"{file_name}.zip")
        
        # Use streaming zip to provide progress and keep event loop alive
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as zipf:
            with zipf.open(file_name, 'w') as dest:
                with open(file_path, 'rb') as src:
                    bytes_read = 0
                    while True:
                        if self.stop_requested: break
                        chunk = src.read(1024 * 1024) # 1MB chunks
                        if not chunk: break
                        dest.write(chunk)
                        bytes_read += len(chunk)
                        self.progress["task_current_bytes"] = bytes_read
                        self.progress["task_progress"] = int((bytes_read / file_size) * 100)
                        if bytes_read % (50 * 1024 * 1024) == 0: # Yield every 50MB
                            await asyncio.sleep(0.001)
            
        return zip_path

    async def compress_folder(self, folder_path: str, temp_dir: str):
        self.progress["current_task"] = "Compressing Folder (Zipping)"
        self.progress["task_progress"] = 0
        self.progress["task_current_bytes"] = 0

        total_bytes = 0
        for root, _, files in os.walk(folder_path):
            for name in files:
                try:
                    total_bytes += os.path.getsize(os.path.join(root, name))
                except FileNotFoundError:
                    continue
        self.progress["task_total_bytes"] = total_bytes

        folder_name = os.path.basename(folder_path.rstrip(os.sep))
        zip_path = os.path.join(temp_dir, f"{folder_name}.zip")
        bytes_read = 0

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as zipf:
            for root, _, files in os.walk(folder_path):
                files.sort()
                for name in files:
                    if self.stop_requested:
                        break
                    file_path = os.path.join(root, name)
                    if not os.path.isfile(file_path):
                        continue
                    arcname = os.path.relpath(file_path, folder_path)
                    with zipf.open(arcname, 'w') as dest:
                        try:
                            with open(file_path, 'rb') as src:
                                while True:
                                    chunk = src.read(ZIP_READ_CHUNK)
                                    if not chunk:
                                        break
                                    dest.write(chunk)
                                    bytes_read += len(chunk)
                                    self.progress["task_current_bytes"] = bytes_read
                                    if total_bytes > 0:
                                        self.progress["task_progress"] = int((bytes_read / total_bytes) * 100)
                                    if bytes_read % (50 * 1024 * 1024) == 0:
                                        await asyncio.sleep(0.001)
                        except FileNotFoundError:
                            continue

        return zip_path

    async def upload_backup(self, file_path: str, channel_id: str, password: str, job_id: int):
        self.progress["active_job_id"] = job_id
        self.progress["status"] = "Active"
        self.progress["current_file"] = os.path.basename(file_path)
        self.progress["last_error"] = None
        initial_file_size = os.path.getsize(file_path)
        encrypted_chunks = []
        zip_path = None
        
        try:
            # 1. Hashing
            file_hash = await self._get_file_hash(file_path)
            if self.stop_requested: return

            # Check DB
            with Session(engine) as session:
                statement = select(UploadedFile).where(
                    UploadedFile.file_path == file_path, 
                    UploadedFile.hash == file_hash,
                    UploadedFile.job_id == job_id
                )
                if session.exec(statement).first():
                    self.progress["status"] = "Skipped (No changes)"
                    return

            # 2. Compress
            temp_dir = "./temp_backups"
            os.makedirs(temp_dir, exist_ok=True)
            zip_path = await self.compress_file(file_path, temp_dir)
            if self.stop_requested: return

            # 3. Encrypt & Split
            self.progress["current_task"] = "Encrypting & Splitting"
            self.progress["task_progress"] = 0
            
            key = self._generate_key(password)
            aesgcm = AESGCM(key)
            zip_size = os.path.getsize(zip_path)
            self.progress["task_total_bytes"] = zip_size
            self.progress["task_current_bytes"] = 0
            
            with open(zip_path, "rb") as f:
                chunk_idx = 0
                while True:
                    if self.stop_requested: break
                    data = f.read(CHUNK_SIZE)
                    if not data: break
                    
                    nonce = os.urandom(12)
                    encrypted_data = aesgcm.encrypt(nonce, data, None)
                    chunk_name = f"{os.path.basename(zip_path)}.{chunk_idx:03d}.enc"
                    chunk_path = os.path.join(temp_dir, chunk_name)
                    
                    with open(chunk_path, "wb") as cf:
                        cf.write(nonce + encrypted_data)
                    
                    encrypted_chunks.append(chunk_path)
                    chunk_idx += 1
                    self.progress["task_current_bytes"] = f.tell()
                    self.progress["task_progress"] = int((f.tell() / zip_size) * 100)
                    await asyncio.sleep(0.001)

            if os.path.exists(zip_path): os.remove(zip_path)
            if self.stop_requested: return

            # 4. Uploading
            self.progress["current_task"] = "Uploading"
            self.progress["task_progress"] = 0
            self.progress["task_current_bytes"] = 0
            self.progress["task_total_bytes"] = sum(os.path.getsize(c) for c in encrypted_chunks)
            
            dest = await self.client.get_entity(channel_id)
            message_ids = []

            for i, chunk in enumerate(encrypted_chunks):
                if self.stop_requested: break
                
                async def progress_callback(current, total):
                    overall_bytes = sum(os.path.getsize(c) for c in encrypted_chunks[:i]) + current
                    self.progress["task_current_bytes"] = overall_bytes
                    self.progress["task_progress"] = int((overall_bytes / self.progress["task_total_bytes"]) * 100)

                msg = await self.client.send_file(dest, chunk, progress_callback=progress_callback)
                message_ids.append(str(msg.id))
                if os.path.exists(chunk): os.remove(chunk)
            
            if self.stop_requested: return

            with Session(engine) as session:
                new_entry = UploadedFile(
                    job_id=job_id, file_path=file_path, hash=file_hash,
                    telegram_message_ids=",".join(message_ids), last_uploaded=datetime.utcnow()
                )
                session.add(new_entry)
                job = session.get(BackupJob, job_id)
                if job:
                    job.total_size_bytes += initial_file_size
                    job.last_successful_backup = datetime.utcnow()
                    session.add(job)
                session.commit()

            self.progress["status"] = "Success"
            self.progress["current_task"] = "Done"

        except Exception as e:
            self.progress["status"] = "Error"
            self.progress["last_error"] = str(e)
            print(f"CRITICAL BACKUP ERROR: {e}")
            # Best-effort cleanup of temp artifacts on failure
            for chunk in encrypted_chunks:
                if os.path.exists(chunk):
                    os.remove(chunk)
            if zip_path and os.path.exists(zip_path):
                os.remove(zip_path)

    async def scan_job_files(self, job_id: int):
        self.stop_requested = False
        self.progress["active_job_id"] = job_id
        self.progress["status"] = "Active"
        self.progress["current_task"] = "Scanning Folder..."
        
        with Session(engine) as session:
            job = session.get(BackupJob, job_id)
            if not job:
                self.progress["status"] = "Error"
                return

            print(f"Starting manual scan for Job {job_id}")
            if not os.path.exists(job.local_path):
                self.progress["status"] = "Error"
                self.progress["current_task"] = "Path not found"
                self.progress["last_error"] = f"Path does not exist: {job.local_path}"
                self.progress["active_job_id"] = None
                return
            if not os.access(job.local_path, os.R_OK):
                self.progress["status"] = "Error"
                self.progress["current_task"] = "No read access"
                self.progress["last_error"] = f"No read permission: {job.local_path}"
                self.progress["active_job_id"] = None
                return
            subfolders = []
            try:
                for name in os.listdir(job.local_path):
                    path = os.path.join(job.local_path, name)
                    if os.path.isdir(path):
                        subfolders.append(path)
            except FileNotFoundError:
                subfolders = []

            subfolders.sort(key=lambda p: os.path.basename(p))
            if len(subfolders) == 0:
                files_seen = 0
            else:
                files_seen = len(subfolders)
            
            for folder_path in subfolders:
                if self.stop_requested:
                    break
                await self.upload_backup_folder(folder_path, job.channel_id, job.password, job_id)
                await asyncio.sleep(0.1)

            if self.stop_requested:
                self.progress["status"] = "Stopped"
            elif files_seen == 0:
                self.progress["status"] = "Idle"
                self.progress["current_task"] = "No files found"
            else:
                self.progress["status"] = "Idle"
                self.progress["current_task"] = "Scan complete"

            self.progress["task_progress"] = 0
            self.progress["task_current_bytes"] = 0
            self.progress["task_total_bytes"] = 0
            self.progress["active_job_id"] = None

    async def upload_backup_folder(self, folder_path: str, channel_id: str, password: str, job_id: int):
        self.progress["active_job_id"] = job_id
        self.progress["status"] = "Active"
        self.progress["current_file"] = os.path.basename(folder_path.rstrip(os.sep))
        self.progress["last_error"] = None
        zip_path = None
        encrypted_chunks = []

        try:
            folder_hash = await self._get_folder_hash(folder_path)
            if self.stop_requested or folder_hash is None:
                return

            with Session(engine) as session:
                statement = select(UploadedFile).where(
                    UploadedFile.file_path == folder_path,
                    UploadedFile.hash == folder_hash,
                    UploadedFile.job_id == job_id
                )
                if session.exec(statement).first():
                    self.progress["status"] = "Skipped (No changes)"
                    return

            temp_dir = "./temp_backups"
            os.makedirs(temp_dir, exist_ok=True)
            zip_path = await self.compress_folder(folder_path, temp_dir)
            if self.stop_requested:
                return

            self.progress["current_task"] = "Encrypting & Splitting"
            self.progress["task_progress"] = 0

            key = self._generate_key(password)
            aesgcm = AESGCM(key)
            zip_size = os.path.getsize(zip_path)
            self.progress["task_total_bytes"] = zip_size
            self.progress["task_current_bytes"] = 0

            with open(zip_path, "rb") as f:
                chunk_idx = 0
                while True:
                    if self.stop_requested:
                        break
                    data = f.read(CHUNK_SIZE)
                    if not data:
                        break
                    nonce = os.urandom(12)
                    encrypted_data = aesgcm.encrypt(nonce, data, None)
                    chunk_name = f"{os.path.basename(zip_path)}.{chunk_idx:03d}.enc"
                    chunk_path = os.path.join(temp_dir, chunk_name)
                    with open(chunk_path, "wb") as cf:
                        cf.write(nonce + encrypted_data)
                    encrypted_chunks.append(chunk_path)
                    chunk_idx += 1
                    self.progress["task_current_bytes"] = f.tell()
                    self.progress["task_progress"] = int((f.tell() / zip_size) * 100)
                    await asyncio.sleep(0.001)

            if os.path.exists(zip_path):
                os.remove(zip_path)
            if self.stop_requested:
                return

            self.progress["current_task"] = "Uploading"
            self.progress["task_progress"] = 0
            self.progress["task_current_bytes"] = 0
            self.progress["task_total_bytes"] = sum(os.path.getsize(c) for c in encrypted_chunks)

            dest = await self.client.get_entity(channel_id)
            message_ids = []

            for i, chunk in enumerate(encrypted_chunks):
                if self.stop_requested:
                    break

                async def progress_callback(current, total):
                    overall_bytes = sum(os.path.getsize(c) for c in encrypted_chunks[:i]) + current
                    self.progress["task_current_bytes"] = overall_bytes
                    self.progress["task_progress"] = int((overall_bytes / self.progress["task_total_bytes"]) * 100)

                msg = await self.client.send_file(dest, chunk, progress_callback=progress_callback)
                message_ids.append(str(msg.id))
                if os.path.exists(chunk):
                    os.remove(chunk)

            if self.stop_requested:
                return

            with Session(engine) as session:
                new_entry = UploadedFile(
                    job_id=job_id, file_path=folder_path, hash=folder_hash,
                    telegram_message_ids=",".join(message_ids), last_uploaded=datetime.utcnow()
                )
                session.add(new_entry)
                job = session.get(BackupJob, job_id)
                if job:
                    job.last_successful_backup = datetime.utcnow()
                    session.add(job)
                session.commit()

            self.progress["status"] = "Success"
            self.progress["current_task"] = "Done"

        except Exception as e:
            self.progress["status"] = "Error"
            self.progress["last_error"] = str(e)
            print(f"CRITICAL BACKUP ERROR: {e}")
        finally:
            for chunk in encrypted_chunks:
                if os.path.exists(chunk):
                    os.remove(chunk)
            if zip_path and os.path.exists(zip_path):
                os.remove(zip_path)
