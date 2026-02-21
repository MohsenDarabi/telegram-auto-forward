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
        self.progress = {
            "current_file": "", 
            "status": "idle", 
            "current_task": "", # "Compressing", "Encrypting", "Uploading"
            "task_progress": 0,  # 0-100
            "active_job_id": None
        }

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
        self.progress["task_progress"] = 10
        
        file_name = os.path.basename(file_path)
        zip_path = os.path.join(temp_dir, f"{file_name}.zip")
        
        # Zip the file
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(file_path, arcname=file_name)
        
        self.progress["task_progress"] = 100
        return zip_path

    async def encrypt_and_split(self, file_path: str, password: str, job_id: int):
        self.progress["current_task"] = "Checking Hash"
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
                self.progress["task_progress"] = int((f.tell() / zip_size) * 100)
                
        # Cleanup zip
        if os.path.exists(zip_path):
            os.remove(zip_path)
            
        return encrypted_chunks, file_hash

    async def upload_backup(self, file_path: str, channel_id: str, password: str, job_id: int):
        self.progress["active_job_id"] = job_id
        self.progress["status"] = "Processing"
        self.progress["current_file"] = os.path.basename(file_path)
        file_size = os.path.getsize(file_path)
        
        try:
            chunks, file_hash = await self.encrypt_and_split(file_path, password, job_id)
            
            if chunks is None:
                self.progress["status"] = "Skipped"
                return

            self.progress["current_task"] = "Uploading"
            self.progress["task_progress"] = 0
            
            dest = await self.client.get_entity(channel_id)
            message_ids = []

            for i, chunk in enumerate(chunks):
                # Telethon send_file progress callback
                async def progress_callback(current, total):
                    chunk_progress = (current / total) * 100
                    overall_progress = int(((i + (current / total)) / len(chunks)) * 100)
                    self.progress["task_progress"] = overall_progress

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
                    job.total_size_bytes += file_size
                    job.last_successful_backup = datetime.utcnow()
                    session.add(job)
                
                session.commit()

            self.progress["status"] = "Success"
            self.progress["current_task"] = "Idle"
        except Exception as e:
            self.progress["status"] = "Error"
            self.progress["current_task"] = f"Error: {str(e)}"
            print(f"Backup Error: {e}")
        finally:
            await asyncio.sleep(5) # Keep success status for 5 seconds
            if self.progress["active_job_id"] == job_id:
                self.progress["status"] = "idle"
                self.progress["current_file"] = ""
                self.progress["current_task"] = ""
                self.progress["task_progress"] = 0
                self.progress["active_job_id"] = None
