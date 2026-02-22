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

# Limit to 1990 MB to be safe (under 2GB)
CHUNK_SIZE = 1990 * 1024 * 1024

class BackupService:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.stop_requested = False
        self.progress = {
            "current_file": "", 
            "status": "idle", 
            "current_task": "", # "Compressing", "Encrypting", "Uploading"
            "task_progress": 0,  # 0-100
            "task_current_bytes": 0, # Bytes processed for current task
            "task_total_bytes": 0,   # Total bytes for current task
            "active_job_id": None
        }

    def stop_scan(self):
        self.stop_requested = True

    def _generate_key(self, password: str) -> bytes:
        return hashlib.sha256(password.encode()).digest()

    def _get_file_hash(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    async def compress_file(self, file_path: str, temp_dir: str):
        self.progress["current_task"] = "Compressing"
        self.progress["task_progress"] = 0
        self.progress["task_current_bytes"] = 0
        self.progress["task_total_bytes"] = os.path.getsize(file_path)
        
        file_name = os.path.basename(file_path)
        zip_path = os.path.join(temp_dir, f"{file_name}.zip")
        
        # Zip the file with progress
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            with open(file_path, 'rb') as f_in:
                bytes_read = 0
                chunk_s = 65536 # Read in 64KB chunks
                while True:
                    chunk = f_in.read(chunk_s)
                    if not chunk:
                        break
                    # Adding a file to a zip with progress is tricky. zipf.write() does not support callbacks.
                    # This simplified approach for progress during zip is less accurate.
                    # A more accurate way would be to create a temporary compressed file with progress
                    # then rename it. But for now, we'll estimate.
                    zipf.writestr(file_name, chunk) 
                    bytes_read += len(chunk)
                    self.progress["task_current_bytes"] = bytes_read
                    self.progress["task_progress"] = int((bytes_read / self.progress["task_total_bytes"]) * 100)
                    await asyncio.sleep(0.001) # Yield to event loop
        
        # After zipping, update total_bytes to the compressed size
        self.progress["task_progress"] = 100
        self.progress["task_current_bytes"] = os.path.getsize(zip_path) # Size of compressed file
        self.progress["task_total_bytes"] = os.path.getsize(zip_path)
        
        return zip_path

    async def encrypt_and_split(self, file_path: str, password: str, job_id: int):
        self.progress["current_task"] = "Checking Hash"
        self.progress["task_progress"] = 0
        self.progress["task_current_bytes"] = 0
        self.progress["task_total_bytes"] = 0

        file_hash = self._get_file_hash(file_path)
        
        with Session(engine) as session:
            statement = select(UploadedFile).where(
                UploadedFile.file_path == file_path, 
                UploadedFile.hash == file_hash,
                UploadedFile.job_id == job_id
            )
            existing = session.exec(statement).first()
            if existing:
                return None, file_hash

        temp_dir = "./temp_backups"
        os.makedirs(temp_dir, exist_ok=True)
        
        # Step 1: Compress
        zip_path = await self.compress_file(file_path, temp_dir)
        
        # Step 2: Encrypt & Split
        self.progress["current_task"] = "Encrypting"
        self.progress["task_progress"] = 0
        
        key = self._generate_key(password)
        aesgcm = AESGCM(key)
        
        file_name = os.path.basename(zip_path)
        encrypted_chunks = []
        nonce = os.urandom(12)
        
        zip_size = os.path.getsize(zip_path)
        self.progress["task_total_bytes"] = zip_size
        self.progress["task_current_bytes"] = 0

        with open(zip_path, "rb") as f:
            chunk_idx = 0
            while True:
                data = f.read(CHUNK_SIZE)
                if not data:
                    break
                
                encrypted_data = aesgcm.encrypt(nonce, data, None)
                chunk_name = f"{file_name}.{chunk_idx:03d}.enc"
                chunk_path = os.path.join(temp_dir, chunk_name)
                
                with open(chunk_path, "wb") as cf:
                    cf.write(nonce + encrypted_data)
                
                encrypted_chunks.append(chunk_path)
                chunk_idx += 1
                self.progress["task_current_bytes"] = f.tell()
                self.progress["task_progress"] = int((f.tell() / zip_size) * 100)
                await asyncio.sleep(0.001) # Yield to event loop
                
        # Cleanup zip
        if os.path.exists(zip_path):
            os.remove(zip_path)
            
        return encrypted_chunks, file_hash

    async def upload_backup(self, file_path: str, channel_id: str, password: str, job_id: int):
        self.progress["active_job_id"] = job_id
        self.progress["status"] = "Processing"
        self.progress["current_file"] = os.path.basename(file_path)
        initial_file_size = os.path.getsize(file_path) # For total_size_bytes update
        
        try:
            chunks, file_hash = await self.encrypt_and_split(file_path, password, job_id)
            
            if chunks is None:
                self.progress["status"] = "Skipped"
                return

            self.progress["current_task"] = "Uploading"
            self.progress["task_progress"] = 0
            self.progress["task_current_bytes"] = 0
            self.progress["task_total_bytes"] = sum(os.path.getsize(c) for c in chunks) # Total encrypted size
            
            dest = await self.client.get_entity(channel_id)
            message_ids = []

            for i, chunk in enumerate(chunks):
                uploaded_this_chunk_bytes = 0
                chunk_total_bytes = os.path.getsize(chunk)
                
                async def progress_callback(current, total):
                    nonlocal uploaded_this_chunk_bytes
                    uploaded_this_chunk_bytes = current
                    
                    # Calculate cumulative bytes for overall progress
                    overall_bytes_uploaded = sum(os.path.getsize(c) for c in chunks[:i]) + current
                    self.progress["task_current_bytes"] = overall_bytes_uploaded
                    self.progress["task_progress"] = int((overall_bytes_uploaded / self.progress["task_total_bytes"]) * 100)
                    await asyncio.sleep(0.001) # Yield to event loop

                msg = await self.client.send_file(
                    dest, 
                    chunk, 
                    progress_callback=progress_callback
                )
                message_ids.append(str(msg.id))
                if os.path.exists(chunk):
                    os.remove(chunk)
            
            with Session(engine) as session:
                new_entry = UploadedFile(
                    job_id=job_id,
                    file_path=file_path,
                    hash=file_hash,
                    telegram_message_ids=",".join(message_ids),
                    last_uploaded=datetime.utcnow()
                )
                session.add(new_entry)
                
                job = session.get(BackupJob, job_id)
                if job:
                    job.total_size_bytes += initial_file_size # Use initial file size for user
                    job.last_successful_backup = datetime.utcnow()
                    session.add(job)
                
                session.commit()

            self.progress["status"] = "Success"
            self.progress["current_task"] = "Done"
            self.progress["task_progress"] = 100
            self.progress["task_current_bytes"] = self.progress["task_total_bytes"]

        except Exception as e:
            self.progress["status"] = "Error"
            self.progress["current_task"] = f"Error: {str(e)}"
            print(f"Backup Error (Job {job_id}): {e}")
        finally:
            await asyncio.sleep(5) # Keep success/error status for 5 seconds
            if self.progress["active_job_id"] == job_id: # Only reset if this job is still active
                self.progress["status"] = "idle"
                self.progress["current_file"] = ""
                self.progress["current_task"] = ""
                self.progress["task_progress"] = 0
                self.progress["task_current_bytes"] = 0
                self.progress["task_total_bytes"] = 0
                self.progress["active_job_id"] = None

    async def scan_job_files(self, job_id: int):
        self.stop_requested = False
        self.progress["active_job_id"] = job_id
        self.progress["status"] = "Scanning"
        self.progress["current_file"] = ""
        self.progress["current_task"] = ""
        
        with Session(engine) as session:
            job = session.get(BackupJob, job_id)
            if not job:
                self.progress["status"] = "Error"
                self.progress["current_task"] = f"Job {job_id} not found"
                await asyncio.sleep(5)
                self.progress["status"] = "idle"
                self.progress["active_job_id"] = None
                return

            print(f"Starting manual scan for Job {job_id}: {job.name} at {job.local_path}")
            
            uploaded_count = 0
            skipped_count = 0
            total_files = 0
            
            # Iterate through files in the local path
            for root, _, files in os.walk(job.local_path):
                if self.stop_requested:
                    break
                for file_name in files:
                    if self.stop_requested:
                        break
                    file_path = os.path.join(root, file_name)
                    if os.path.isfile(file_path): # Ensure it's a file, not a directory
                        total_files += 1
                        print(f"Processing: {file_path}")
                        self.progress["current_file"] = os.path.basename(file_path)
                        self.progress["status"] = f"Processing File {total_files}"
                        
                        try:
                            await self.upload_backup(file_path, job.channel_id, job.password, job_id)
                            
                            if self.progress["status"] == "Skipped":
                                skipped_count += 1
                            elif self.progress["status"] == "Success":
                                uploaded_count += 1

                        except Exception as e:
                            print(f"Error during scan of {file_path}: {e}")
                            self.progress["status"] = "Error"
                            self.progress["current_task"] = f"Error: {str(e)}"
                        
                        await asyncio.sleep(0.1)

            if self.stop_requested:
                self.progress["status"] = "Stopped"
                self.progress["current_task"] = "Sync cancelled by user."
            else:
                self.progress["status"] = "Scan Complete"
                self.progress["current_task"] = f"Uploaded {uploaded_count}, Skipped {skipped_count} of {total_files} files."
            
            self.progress["task_progress"] = 100
            await asyncio.sleep(5)
            self.progress["status"] = "idle"
            self.progress["current_file"] = ""
            self.progress["current_task"] = ""
            self.progress["task_progress"] = 0
            self.progress["task_current_bytes"] = 0
            self.progress["task_total_bytes"] = 0
            self.progress["active_job_id"] = None
