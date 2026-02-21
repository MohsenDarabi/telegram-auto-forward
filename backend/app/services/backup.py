import os
import hashlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from telethon import TelegramClient
from ..core.config import settings
from ..db.models import UploadedFile, engine
from sqlmodel import Session, select
import asyncio
from datetime import datetime

# Limit to 1990 MB to be safe (under 2GB)
CHUNK_SIZE = 1990 * 1024 * 1024

class BackupService:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.progress = {"current_file": "", "status": "idle", "uploaded": 0}

    def _generate_key(self, password: str) -> bytes:
        return hashlib.sha256(password.encode()).digest()

    def _get_file_hash(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    async def encrypt_and_split(self, file_path: str, password: str):
        key = self._generate_key(password)
        aesgcm = AESGCM(key)
        
        # Check if already uploaded and unchanged
        file_hash = self._get_file_hash(file_path)
        with Session(engine) as session:
            statement = select(UploadedFile).where(UploadedFile.file_path == file_path, UploadedFile.hash == file_hash)
            existing = session.exec(statement).first()
            if existing:
                return None, file_hash

        temp_dir = "./temp_backups"
        os.makedirs(temp_dir, exist_ok=True)
        
        file_name = os.path.basename(file_path)
        encrypted_chunks = []
        nonce = os.urandom(12)
        
        with open(file_path, "rb") as f:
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
                
        return encrypted_chunks, file_hash

    async def upload_backup(self, file_path: str, channel_id: str, password: str):
        self.progress["status"] = "processing"
        self.progress["current_file"] = file_path
        
        try:
            chunks, file_hash = await self.encrypt_and_split(file_path, password)
            
            if chunks is None:
                self.progress["status"] = "skipped (no change)"
                return

            dest = await self.client.get_entity(channel_id)
            message_ids = []

            for chunk in chunks:
                self.progress["status"] = f"uploading {os.path.basename(chunk)}"
                msg = await self.client.send_file(dest, chunk)
                message_ids.append(str(msg.id))
                if os.path.exists(chunk):
                    os.remove(chunk)
            
            # Save to DB
            with Session(engine) as session:
                new_entry = UploadedFile(
                    file_path=file_path,
                    hash=file_hash,
                    telegram_message_ids=",".join(message_ids),
                    last_uploaded=datetime.utcnow()
                )
                session.add(new_entry)
                session.commit()

            self.progress["status"] = "success"
        except Exception as e:
            self.progress["status"] = f"error: {str(e)}"
            print(f"Backup Error: {e}")
        finally:
            self.progress["current_file"] = ""
