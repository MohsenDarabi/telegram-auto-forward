from sqlmodel import SQLModel, Field, create_engine, Session
from typing import Optional
from datetime import datetime

class UploadedFile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    file_path: str = Field(index=True)
    hash: str
    last_uploaded: datetime = Field(default_factory=datetime.utcnow)
    telegram_message_ids: str # Comma separated IDs of chunks

sqlite_file_name = "app.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"
engine = create_engine(sqlite_url)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
