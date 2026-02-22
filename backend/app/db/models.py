import os
from sqlmodel import SQLModel, Field, create_engine, Session
from typing import Optional
from datetime import datetime

# Get the directory of the current file (models.py)
# models.py is in backend/app/db/
# We want the db to be in backend/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Two levels up: backend/app/db/ -> backend/app/ -> backend/
db_path = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "app.db"))
sqlite_url = f"sqlite:///{db_path}"
engine = create_engine(sqlite_url)

class UploadedFile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: Optional[int] = Field(default=None, index=True)
    file_path: str = Field(index=True)
    hash: str
    last_uploaded: datetime = Field(default_factory=datetime.utcnow)
    telegram_message_ids: str

class BackupJob(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    local_path: str
    channel_id: str
    password: str
    is_active: bool = Field(default=True)
    total_size_bytes: int = Field(default=0)
    last_successful_backup: Optional[datetime] = Field(default=None)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
