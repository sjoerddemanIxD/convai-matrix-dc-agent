import asyncio
import logging
import time
import ollama
import os
import sys

from nio import (
    AsyncClient,
    InviteEvent,
    LoginResponse,
    MatrixRoom,
    RoomMessageText,
)

import config
from memory import MemoryManager

# --- Setup ---
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.DEBUG)

# --- Lock File ---
LOCK_FILE = "bot.lock"

class Bot:
    """A Matrix bot that uses a MemoryManager for conversation context."""

    def __init__(self):
        self.client = AsyncClient(config.HOMESERVER, config.USER_ID)
        self.start_time_ms = int(time.time() * 1000)
        self.memory = MemoryManager()

    async def start(self):
        """Start the bot with a clean startup sequence."""
        LOGGER.info("--- Starting AI Agent ---")
        
        LOGGER.info("Logging in...")
        response = await self.client.login(config.PASSWORD)
        if not isinstance(response, LoginResponse):
            LOGGER.error(f"Failed to log in: {response}")
            return
        LOGGER.info("Successfully logged in.")
        
        self.client.add_event_callback(self.invite_callback, InviteEvent)

        LOGGER.info("Performing initial sync to get room list...")
        await self.client.sync()

        LOGGER.info("Sending startup message to all joined rooms...")
        for room_id in self.client.rooms:
            room = self.client.rooms[room_id]
            if room.is_group or room.is_direct:
                LOGGER.debug(f"Sending startup message to {room.display_name} ({room_id})")
                try:
                    await self.client.room_send(
                        room_id=room_id,
                        message_type="m.room.message",
                        content={"msgtype": "m.text", "body": "Ik ben er weer!"},
                    )
                except Exception as e:
                    LOGGER.error(f"Failed to send startup message to {room_id}: {e}")

        LOGGER.info("Registering message callback and starting main loop...")
        self.client.add_event_callback(self.message_callback, RoomMessageText)

        try:
            await self.client.sync_forever(timeout=30000, full_state=False)
        finally:
            LOGGER.info("Logging out...")
            await self.client.logout()
            await self.client.close()

    async def invite_callback(self, room: MatrixRoom, event: InviteEvent):
        """Callback for when the bot is invited to a room."""
        LOGGER.info(f"Got an invite to {room.room_id} from {event.sender}.")
        await self.client.join(room.room_id)
        LOGGER.info(f"Joined {room.room_id}")

    async def message_callback(self, room: MatrixRoom, event: RoomMessageText):
        """Callback for when a message is sent in a room."""
        if event.server_timestamp < self.start_time_ms:
            return

        if event.sender == self.client.user_id or event.body == "Ik ben er weer!":
            return

        # --- Admin Commands ---
        if event.sender == config.ADMIN_USER and event.body.strip() == "!reset_memory":
            self.memory.reset_room_memory(room.room_id)
            await self.client.room_send(
                room_id=room.room_id,
                message_type="m.room.message",
                content={"msgtype": "m.text", "body": "Mijn geheugen voor deze kamer is gereset."},
            )
            return

        LOGGER.info(f"Message received in room {room.room_id} from {event.sender}: {event.body}")
        
        message_body = event.body.strip()
        if not message_body:
            return
        
        # Add user message to memory
        self.memory.add_message(room.room_id, event.sender, message_body)

        # Retrieve context for the prompt
        retrieved_docs, short_term_history = self.memory.retrieve_context(room.room_id, message_body)

        system_prompt = (
            "You are a helpful AI assistant. "
            "Use the following context from past conversations to answer the user's question. "
            "If the context is not relevant, answer based on your general knowledge.\n\n"
            "--- CONTEXT ---\n"
            f"{retrieved_docs}\n"
            "--- END CONTEXT ---"
        )
        
        messages_for_llm = [{'role': 'system', 'content': system_prompt}] + short_term_history

        try:
            await self.client.room_typing(room.room_id, typing_state=True, timeout=60000)
            response = await ollama.AsyncClient().chat(model='llama3', messages=messages_for_llm)
            response_content = response['message']['content']
            
            # Add bot's response to short-term memory
            self.memory.add_bot_response(room.room_id, response_content)

            await self.client.room_send(
                room_id=room.room_id,
                message_type="m.room.message",
                content={"msgtype": "m.text", "body": response_content},
            )
            LOGGER.info(f"Sent RAG response to {room.room_id}")

        except Exception as e:
            LOGGER.error(f"Error in message_callback: {e}")
        finally:
            await self.client.room_typing(room.room_id, typing_state=False)

if __name__ == "__main__":
    if os.path.exists(LOCK_FILE):
        LOGGER.error("Lock file exists. Another instance of the bot may be running. Exiting.")
        sys.exit(1)
    
    try:
        with open(LOCK_FILE, "w") as f:
            f.write(str(os.getpid()))
            
        bot = Bot()
        asyncio.run(bot.start())
        
    except KeyboardInterrupt:
        LOGGER.info("Bot stopped.")
    finally:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
