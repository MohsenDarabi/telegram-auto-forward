import asyncio
from fastapi import FastAPI, BackgroundTasks
from telethon import TelegramClient
from .core.config import settings
from .services.forwarder import ForwarderService
from contextlib import asynccontextmanager

# Global state
client = TelegramClient(settings.SESSION_NAME, settings.API_ID, settings.API_HASH)
forwarder = ForwarderService(client)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Connect Telegram Client
    await client.start()
    print("Telegram Client Started")
    yield
    # Shutdown: Disconnect
    await client.disconnect()
    print("Telegram Client Disconnected")

app = FastAPI(title="Telegram Forwarder & Cloud", lifespan=lifespan)

@app.get("/status")
async def get_status():
    return {
        "forwarder": forwarder.progress,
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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
