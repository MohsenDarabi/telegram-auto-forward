from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from telethon import TelegramClient
from sqlmodel import Session, select
from .core.config import settings
from .services.forwarder import ForwarderService
from .services.backup import BackupService
from .services.watcher import WatcherService
from .db.models import create_db_and_tables, BackupJob, engine
from contextlib import asynccontextmanager
from typing import List
import asyncio
import subprocess

def _pick_folder_macos():
    # Uses macOS folder picker via AppleScript. Requires the host app (Terminal) to have filesystem access.
    script = 'POSIX path of (choose folder with prompt "Select backup folder")'
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Folder picker cancelled")
    return result.stdout.strip()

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
    watcher.set_loop(asyncio.get_running_loop())
    
    # Start active backup jobs
    with Session(engine) as session:
        active_jobs = session.exec(select(BackupJob).where(BackupJob.is_active == True)).all()
        for job in active_jobs:
            watcher.start_job(job.id, job.local_path, job.channel_id, job.password)
            
    print("Telegram Client Started & DB Initialized")
    yield
    # Shutdown
    watcher.stop_all()
    await client.disconnect()
    print("Telegram Client Disconnected")

app = FastAPI(title="Telegram Forwarder & Cloud", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/status")
async def get_status():
    return {
        "forwarder": forwarder.progress,
        "backup": backup_service.progress,
        "is_connected": client.is_connected()
    }

@app.post("/backup/pick-folder")
async def pick_folder():
    try:
        return {"path": _pick_folder_macos()}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# Forwarder Endpoints
@app.post("/forwarder/start")
async def start_forwarder(background_tasks: BackgroundTasks, source: str = None, dest: str = None, start_id: int = 0):
    source = source or settings.SOURCE_CHANNEL
    dest = dest or settings.DEST_CHANNEL
    background_tasks.add_task(forwarder.start_forwarding, source, dest, start_id)
    return {"message": "Forwarding started"}

@app.post("/forwarder/stop")
async def stop_forwarder():
    forwarder.stop()
    return {"message": "Forwarding stopped"}

# Backup Job Endpoints (CRUD)
@app.get("/backup/jobs", response_model=List[BackupJob])
async def list_jobs():
    with Session(engine) as session:
        return session.exec(select(BackupJob)).all()

@app.post("/backup/jobs", response_model=BackupJob)
async def create_job(job: BackupJob):
    with Session(engine) as session:
        session.add(job)
        session.commit()
        session.refresh(job)
        if job.is_active:
            watcher.start_job(job.id, job.local_path, job.channel_id, job.password)
        return job

@app.delete("/backup/jobs/{job_id}")
async def delete_job(job_id: int):
    with Session(engine) as session:
        job = session.get(BackupJob, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        watcher.stop_job(job_id)
        session.delete(job)
        session.commit()
        return {"message": "Job deleted"}

@app.post("/backup/jobs/{job_id}/toggle")
async def toggle_job(job_id: int):
    print(f"--- TOGGLE REQUEST RECEIVED FOR JOB {job_id} ---")
    with Session(engine) as session:
        job = session.get(BackupJob, job_id)
        if not job:
            print(f"ERROR: Job {job_id} not found in database")
            raise HTTPException(status_code=404, detail="Job not found")
        
        # Toggle
        job.is_active = not job.is_active
        print(f"New state for Job {job_id}: {'ACTIVE' if job.is_active else 'INACTIVE'}")
        
        if job.is_active:
            print(f"Starting watcher for: {job.local_path}")
            watcher.start_job(job.id, job.local_path, job.channel_id, job.password)
        else:
            print(f"Stopping watcher for: {job.id}")
            watcher.stop_job(job_id)
            
        session.add(job)
        session.commit()
        session.refresh(job)
        print(f"Database updated for Job {job_id}")
        return job

@app.post("/backup/jobs/{job_id}/scan-now")
async def scan_job_manually(job_id: int, background_tasks: BackgroundTasks):
    print(f"--- MANUAL SCAN REQUEST RECEIVED FOR JOB {job_id} ---")
    background_tasks.add_task(backup_service.scan_job_files, job_id)
    return {"message": f"Manual scan for Job {job_id} started in background."}

@app.post("/backup/jobs/stop")
async def stop_scan_manually():
    print(f"--- STOP SCAN REQUEST RECEIVED ---")
    backup_service.stop_scan()
    return {"message": "Stop requested."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
