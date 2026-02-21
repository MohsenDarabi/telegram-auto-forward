from sqlmodel import SQLModel, Field, create_engine, Session
from typing import Optional
from datetime import datetime

class UploadedFile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: Optional[int] = Field(default=None, index=True) # Link to job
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

sqlite_file_name = "app.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"
engine = create_engine(sqlite_url)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
