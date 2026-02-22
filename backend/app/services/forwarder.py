import asyncio
import random
import os
from telethon import TelegramClient, errors
from telethon.tl.types import MessageService
from ..core.config import settings

class ForwarderService:
    def __init__(self, client: TelegramClient):
        self.client = client
        self.is_running = False
        self.progress = {"current": 0, "total": 0, "status": "idle", "last_error": None}

    async def start_forwarding(self, source_url: str, dest_url: str, start_id: int = 0):
        if self.is_running:
            return
        
        self.is_running = True
        self.progress["status"] = "running"
        self.progress["last_error"] = None
        
        try:
            if not source_url or not dest_url:
                self.progress["status"] = "error"
                self.progress["last_error"] = "Source and destination channels are required."
                return

            source = await self.client.get_entity(source_url)
            destination = await self.client.get_entity(dest_url)

            total_messages_info = await self.client.get_messages(source, limit=0)
            self.progress["total"] = total_messages_info.total
            self.progress["current"] = 0

            async for message in self.client.iter_messages(source, reverse=True, offset_id=start_id):
                if not self.is_running:
                    break

                self.progress["current"] += 1
                
                if isinstance(message, MessageService):
                    continue

                try:
                    if message.media:
                        file_path = await self.client.download_media(message)
                        if file_path:
                            await self.client.send_file(
                                destination,
                                file_path,
                                caption=message.text,
                                formatting_entities=message.entities
                            )
                            if os.path.exists(file_path):
                                os.remove(file_path)
                        elif message.text:
                             await self.client.send_message(destination, message.text, formatting_entities=message.entities)
                    elif message.text:
                        await self.client.send_message(destination, message.text, formatting_entities=message.entities)

                    await asyncio.sleep(random.uniform(1, 3))

                except errors.FloodWaitError as e:
                    await asyncio.sleep(e.seconds)
                except Exception as e:
                    self.progress["last_error"] = str(e)
                    print(f"Error: {e}")
                    continue

        finally:
            self.is_running = False
            if self.progress["status"] != "error":
                self.progress["status"] = "finished"

    def stop(self):
        self.is_running = False
