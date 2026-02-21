import asyncio
from fastapi import FastAPI, BackgroundTasks
from telethon import TelegramClient
from .core.config import settings
from .services.forwarder import ForwarderService
from .services.backup import BackupService
from .services.watcher import WatcherService
from .db.models import create_db_and_tables
from contextlib import asynccontextmanager

# Global state
client = TelegramClient(settings.SESSION_NAME, settings.API_ID, settings.API_HASH)
forwarder = ForwarderService(client)
backup_service = BackupService(client)
watcher = WatcherService(backup_service)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    create_db_and_tables()
    await client.start()
    print("Telegram Client Started & DB Initialized")
    yield
    # Shutdown
    watcher.stop()
    await client.disconnect()
    print("Telegram Client Disconnected")

app = FastAPI(title="Telegram Forwarder & Cloud", lifespan=lifespan)

@app.get("/status")
async def get_status():
    return {
        "forwarder": forwarder.progress,
        "backup": backup_service.progress,
        "is_connected": client.is_connected()
    }

@app.post("/forwarder/start")
async def start_forwarder(background_tasks: BackgroundTasks, source: str = None, dest: str = None, start_id: int = 0):
    source = source or settings.SOURCE_CHANNEL
    dest = dest or settings.DEST_CHANNEL
    background_tasks.add_task(forwarder.start_forwarding, source, dest, start_id)
    return {"message": "Forwarding started in background"}

@app.post("/forwarder/stop")
async def stop_forwarder():
    forwarder.stop()
    return {"message": "Forwarding stopped"}

@app.post("/backup/upload")
async def trigger_backup(background_tasks: BackgroundTasks, file_path: str, channel_id: str, password: str):
    background_tasks.add_task(backup_service.upload_backup, file_path, channel_id, password)
    return {"message": "Backup started in background"}

@app.post("/backup/watch")
async def start_watch(path: str, channel_id: str, password: str):
    watcher.start(path, channel_id, password)
    return {"message": f"Started watching {path}"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
