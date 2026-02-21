import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from .backup import BackupService
import asyncio

class BackupHandler(FileSystemEventHandler):
    def __init__(self, backup_service: BackupService, channel_id: str, password: str, loop):
        self.backup_service = backup_service
        self.channel_id = channel_id
        self.password = password
        self.loop = loop

    def on_modified(self, event):
        if not event.is_directory:
            print(f"File modified: {event.src_path}")
            # Schedule backup
            asyncio.run_coroutine_threadsafe(
                self.backup_service.upload_backup(event.src_path, self.channel_id, self.password),
                self.loop
            )

    def on_created(self, event):
        if not event.is_directory:
            print(f"File created: {event.src_path}")
            asyncio.run_coroutine_threadsafe(
                self.backup_service.upload_backup(event.src_path, self.channel_id, self.password),
                self.loop
            )

class WatcherService:
    def __init__(self, backup_service: BackupService):
        self.backup_service = backup_service
        self.observer = Observer()

    def start(self, path: str, channel_id: str, password: str):
        loop = asyncio.get_event_loop()
        handler = BackupHandler(self.backup_service, channel_id, password, loop)
        self.observer.schedule(handler, path, recursive=True)
        self.observer.start()
        print(f"Watching folder: {path}")

    def stop(self):
        self.observer.stop()
        self.observer.join()
