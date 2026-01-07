import asyncio
import logging
import time
import ollama
import chromadb
from sentence_transformers import SentenceTransformer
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

# --- Setup ---
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
LOGGER = logging.getLogger(__name__)
LOGGER.setLevel(logging.DEBUG)

# --- Lock File ---
LOCK_FILE = "bot.lock"

# Load the embedding model once
EMBEDDING_MODEL = SentenceTransformer('all-MiniLM-L6-v2')


class Bot:
    """A Matrix bot with short-term and long-term (RAG) memory."""

    def __init__(self):
        self.client = AsyncClient(config.HOMESERVER, config.USER_ID)
        self.start_time_ms = int(time.time() * 1000)

        self.conversation_histories = {}
        self.max_history_length = 20

        self.db_client = chromadb.PersistentClient(path="./db_data")
        self.collection = self.db_client.get_or_create_collection(name="chat_history")
        self.doc_id_counter = 0


    async def start(self):
        """Start the bot with a clean startup sequence."""
        LOGGER.info("--- Starting AI Agent with RAG memory ---")
        
        if self.collection.count() > 0:
            self.doc_id_counter = self.collection.count()
            LOGGER.info(f"Loaded existing database with {self.doc_id_counter} documents.")

        LOGGER.info("Logging in...")
        response = await self.client.login(config.PASSWORD)
        if not isinstance(response, LoginResponse):
            LOGGER.error(f"Failed to log in: {response}")
            return
        LOGGER.info("Successfully logged in.")
        
        # Add invite callback from the start to accept any missed invites
        self.client.add_event_callback(self.invite_callback, InviteEvent)

        # 1. Perform an initial sync without the message callback.
        # This populates client state (e.g., joined rooms) without
        # processing all the old messages.
        LOGGER.info("Performing initial sync to get room list...")
        await self.client.sync()

        # 2. Send the startup message to all joined rooms.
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

        # 3. Now, add the message callback and start the main sync loop.
        # From now on, it will only process new messages.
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
        # The timestamp check is now a fallback, as the new startup sequence
        # should prevent this from being called for old messages.
        if event.server_timestamp < self.start_time_ms:
            LOGGER.debug(f"Ignoring old message from sync in {room.room_id}")
            return

        if event.sender == self.client.user_id or event.body == "Ik ben er weer!":
            return

        # --- Admin Commands ---
        if event.sender == config.ADMIN_USER and event.body.strip() == "!reset_memory":
            LOGGER.info(f"Admin command received: Resetting memory for room {room.room_id}")
            
            # Reset short-term memory
            if room.room_id in self.conversation_histories:
                del self.conversation_histories[room.room_id]
            
            # Reset long-term memory
            self.collection.delete(where={"room_id": room.room_id})
            
            await self.client.room_send(
                room_id=room.room_id,
                message_type="m.room.message",
                content={"msgtype": "m.text", "body": "Mijn geheugen voor deze kamer is gereset."},
            )
            LOGGER.info(f"Memory reset for room {room.room_id}")
            return

        LOGGER.info(f"Message received in room {room.room_id} from {event.sender}: {event.body}")
        
        message_body = event.body.strip()
        if not message_body:
            return
            
        self.collection.add(
            documents=[message_body],
            metadatas=[{"room_id": room.room_id, "sender": event.sender}],
            ids=[str(self.doc_id_counter)]
        )
        self.doc_id_counter += 1

        results = self.collection.query(query_texts=[message_body], n_results=5)
        retrieved_docs = "\n".join(results['documents'][0])

        short_term_history = self.conversation_histories.setdefault(room.room_id, [])
        short_term_history.append({'role': 'user', 'content': message_body})
        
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
            
            short_term_history.append({'role': 'assistant', 'content': response_content})
            
            if len(short_term_history) > self.max_history_length:
                self.conversation_histories[room.room_id] = short_term_history[-self.max_history_length:]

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
        # Create lock file
        with open(LOCK_FILE, "w") as f:
            f.write(str(os.getpid()))
            
        bot = Bot()
        asyncio.run(bot.start())
        
    except KeyboardInterrupt:
        LOGGER.info("Bot stopped.")
    finally:
        # Clean up lock file
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)

