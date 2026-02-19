import asyncio
import random
import time
import os
from telethon import TelegramClient, errors
from telethon.tl.types import MessageService
from dotenv import load_dotenv

# --- Configuration ---
load_dotenv()

API_ID = int(os.getenv('API_ID', 0))
API_HASH = os.getenv('API_HASH')
SESSION_NAME = 'userbot_session_2'

SOURCE_CHANNEL = 'https://t.me/deutsch_perfekt'
DEST_CHANNEL = 'https://t.me/+6XlnCD4vpDthZDZi'
START_MESSAGE_ID = 0  # Set this to resume from a specific message ID

# Delay settings
MIN_DELAY = 1
MAX_DELAY = 3

async def main():
    async with TelegramClient(SESSION_NAME, API_ID, API_HASH) as client:
        print(f"Logged in as: {(await client.get_me()).username}")

        # Ensure we have access to the channels
        source = await client.get_entity(SOURCE_CHANNEL)
        destination = await client.get_entity(DEST_CHANNEL)

        print(f"Starting to copy messages from {source.title} to {destination.title}...")

        # Count total messages for progress tracking (approximate if filtered)
        # Note: get_messages with limit=0 just to get the total count
        total_messages_info = await client.get_messages(source, limit=0)
        total_count = total_messages_info.total

        # Iterating through messages in reverse order (oldest to newest)
        # We use min_id = START_MESSAGE_ID to resume
        count = 0
        async for message in client.iter_messages(source, reverse=True, offset_id=START_MESSAGE_ID):
            count += 1
            
            # Skip service messages (like group title changes, pinned messages notifications, etc.)
            if isinstance(message, MessageService):
                print(f"[{count}/{total_count}] Skipping service message {message.id}")
                continue

            try:
                print(f"[{count}/{total_count}] Copying message {message.id}...")

                if message.media:
                    # Download media locally to bypass forwarding restrictions
                    # This also removes the "Forwarded from" tag
                    file_path = await client.download_media(message)
                    
                    if file_path:
                        await client.send_file(
                            destination,
                            file_path,
                            caption=message.text,
                            formatting_entities=message.entities
                        )
                        # Remove the temporary file after upload
                        if os.path.exists(file_path):
                            os.remove(file_path)
                    else:
                        # Sometimes download_media returns None for certain media types or errors
                        if message.text:
                             await client.send_message(destination, message.text, formatting_entities=message.entities)
                elif message.text:
                    # Just text message
                    await client.send_message(destination, message.text, formatting_entities=message.entities)

                # Anti-spam delay
                delay = random.uniform(MIN_DELAY, MAX_DELAY)
                await asyncio.sleep(delay)

            except errors.FloodWaitError as e:
                print(f"FloodWaitError: Need to wait for {e.seconds} seconds.")
                await asyncio.sleep(e.seconds)
                # After waiting, we might want to retry this message, 
                # but for simplicity, the script will naturally continue in the next iteration.
                # To be safer, we decrement count so the progress display stays accurate if we were to retry.
                count -= 1 
                continue 

            except Exception as e:
                print(f"Error copying message {message.id}: {e}")
                # Log error and skip to the next message as requested
                with open("errors.log", "a") as error_file:
                    error_file.write(f"Failed message ID {message.id}: {str(e)}\n")
                continue

        print("Finished copying messages!")

if __name__ == "__main__":
    asyncio.run(main())
