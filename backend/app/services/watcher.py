import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from .backup import BackupService
import asyncio

class BackupHandler(FileSystemEventHandler):
    def __init__(self, backup_service: BackupService, channel_id: str, password: str, job_id: int, loop):
        self.backup_service = backup_service
        self.channel_id = channel_id
        self.password = password
        self.job_id = job_id
        self.loop = loop

    def on_modified(self, event):
        if not event.is_directory:
            print(f"File modified (Job {self.job_id}): {event.src_path}")
            asyncio.run_coroutine_threadsafe(
                self.backup_service.upload_backup(event.src_path, self.channel_id, self.password, self.job_id),
                self.loop
            )

    def on_created(self, event):
        if not event.is_directory:
            print(f"File created (Job {self.job_id}): {event.src_path}")
            asyncio.run_coroutine_threadsafe(
                self.backup_service.upload_backup(event.src_path, self.channel_id, self.password, self.job_id),
                self.loop
            )

class WatcherService:
    def __init__(self, backup_service: BackupService):
        self.backup_service = backup_service
        self.observers = {} # Map job_id to observer

    def start_job(self, job_id: int, path: str, channel_id: str, password: str):
        if job_id in self.observers:
            self.stop_job(job_id)
            
        loop = asyncio.get_event_loop()
        observer = Observer()
        handler = BackupHandler(self.backup_service, channel_id, password, job_id, loop)
        observer.schedule(handler, path, recursive=True)
        observer.start()
        self.observers[job_id] = observer
        print(f"Watching folder (Job {job_id}): {path}")

    def stop_job(self, job_id: int):
        if job_id in self.observers:
            observer = self.observers.pop(job_id)
            observer.stop()
            observer.join()
            print(f"Stopped watching folder for Job {job_id}")

    def stop_all(self):
        for job_id in list(self.observers.keys()):
            self.stop_job(job_id)
