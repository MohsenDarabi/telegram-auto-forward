import os
from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()

class Settings(BaseModel):
    API_ID: int = int(os.getenv("API_ID", 0))
    API_HASH: str = os.getenv("API_HASH", "")
    SESSION_NAME: str = os.getenv("SESSION_NAME", "userbot_session")
    
    # Backup Settings
    BACKUP_DIR: str = os.getenv("BACKUP_DIR", "./backups")
    ENCRYPTION_KEY: str = os.getenv("ENCRYPTION_KEY", "")
    
    # Forwarder Settings
    SOURCE_CHANNEL: str = os.getenv("SOURCE_CHANNEL", "")
    DEST_CHANNEL: str = os.getenv("DEST_CHANNEL", "")
    
    # Database
    DATABASE_URL: str = "sqlite:///./app.db"

settings = Settings()
