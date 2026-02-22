import time
import os
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from .backup import BackupService
import asyncio

class BackupHandler(FileSystemEventHandler):
    def __init__(self, backup_service: BackupService, channel_id: str, password: str, job_id: int, loop, job_root: str):
        self.backup_service = backup_service
        self.channel_id = channel_id
        self.password = password
        self.job_id = job_id
        self.loop = loop
        self.job_root = os.path.abspath(job_root)

    def _get_top_level_folder(self, path: str):
        try:
            rel = os.path.relpath(path, self.job_root)
        except ValueError:
            return None
        if rel.startswith(".."):
            return None
        parts = rel.split(os.sep)
        if len(parts) == 0:
            return None
        return os.path.join(self.job_root, parts[0])

    def on_modified(self, event):
        if not event.is_directory:
            top = self._get_top_level_folder(event.src_path)
            if not top:
                return
            print(f"Folder modified (Job {self.job_id}): {top}")
            asyncio.run_coroutine_threadsafe(
                self.backup_service.upload_backup_folder(top, self.channel_id, self.password, self.job_id),
                self.loop
            )

    def on_created(self, event):
        if not event.is_directory:
            top = self._get_top_level_folder(event.src_path)
            if not top:
                return
            print(f"Folder created (Job {self.job_id}): {top}")
            asyncio.run_coroutine_threadsafe(
                self.backup_service.upload_backup_folder(top, self.channel_id, self.password, self.job_id),
                self.loop
            )

class WatcherService:
    def __init__(self, backup_service: BackupService):
        self.backup_service = backup_service
        self.observers = {} # Map job_id to observer
        self.loop = None

    def set_loop(self, loop):
        self.loop = loop

    def start_job(self, job_id: int, path: str, channel_id: str, password: str):
        if job_id in self.observers:
            self.stop_job(job_id)

        loop = self.loop
        if loop is None:
            # Avoid crashing; without a running loop uploads cannot be scheduled.
            print("WatcherService loop is not set; cannot start job.")
            return

        if not os.path.exists(path):
            print(f"Watch path does not exist: {path}")
            return
        if not os.access(path, os.R_OK):
            print(f"No read access to watch path: {path}")
            return

        observer = Observer()
        handler = BackupHandler(self.backup_service, channel_id, password, job_id, loop, path)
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
