import logging
import chromadb
from sentence_transformers import SentenceTransformer

LOGGER = logging.getLogger(__name__)

class MemoryManager:
    """Manages the short-term and long-term memory for the AI agent."""

    def __init__(self, db_path="./db_data", max_history_length=20):
        """
        Initializes the MemoryManager.

        Args:
            db_path (str): Path to the persistent ChromaDB storage.
            max_history_length (int): The number of messages to keep in short-term memory.
        """
        LOGGER.info("Initializing MemoryManager...")
        # Short-term memory (sliding window)
        self.conversation_histories = {}
        self.max_history_length = max_history_length

        # Long-term memory (RAG)
        self.db_client = chromadb.PersistentClient(path=db_path)
        self.collection = self.db_client.get_or_create_collection(name="chat_history")
        
        # Initialize doc counter from existing DB
        self.doc_id_counter = self.collection.count()
        if self.doc_id_counter > 0:
            LOGGER.info(f"Loaded existing database with {self.doc_id_counter} documents.")

    def add_message(self, room_id, sender, message):
        """
        Adds a message to both short-term and long-term memory.

        Args:
            room_id (str): The ID of the room where the message was sent.
            sender (str): The sender of the message.
            message (str): The content of the message.
        """
        # Store in long-term memory
        self.collection.add(
            documents=[message],
            metadatas=[{"room_id": room_id, "sender": sender}],
            ids=[str(self.doc_id_counter)]
        )
        self.doc_id_counter += 1
        LOGGER.debug(f"Stored message '{message}' from {sender} in room {room_id} into ChromaDB.")

        # Add to short-term memory
        history = self.conversation_histories.setdefault(room_id, [])
        history.append({'role': 'user', 'content': message})

    def retrieve_context(self, room_id, query_text, n_results=5):
        """
        Retrieves relevant context from long-term memory and gets the short-term history.

        Args:
            room_id (str): The ID of the room to retrieve context for.
            query_text (str): The current message to use for querying long-term memory.
            n_results (int): The number of relevant documents to retrieve.

        Returns:
            tuple: A tuple containing the retrieved long-term context (str) and
                   the short-term conversation history (list).
        """
        # Retrieve from long-term memory
        results = self.collection.query(
            query_texts=[query_text],
            n_results=n_results
        )
        retrieved_docs = "\n".join(results['documents'][0])
        LOGGER.debug(f"Retrieved {len(results['documents'][0])} docs from ChromaDB for query: '{query_text}'")

        # Get short-term memory
        short_term_history = self.conversation_histories.get(room_id, [])

        return retrieved_docs, short_term_history

    def add_bot_response(self, room_id, response):
        """
        Adds the bot's own response to the short-term memory and trims the history.

        Args:
            room_id (str): The ID of the room.
            response (str): The bot's response message.
        """
        history = self.conversation_histories.setdefault(room_id, [])
        history.append({'role': 'assistant', 'content': response})

        # Trim history if it exceeds the max length
        if len(history) > self.max_history_length:
            self.conversation_histories[room_id] = history[-self.max_history_length:]
            LOGGER.debug(f"Trimmed short-term history for room {room_id}.")

    def reset_room_memory(self, room_id):
        """
        Resets both short-term and long-term memory for a specific room.

        Args:
            room_id (str): The ID of the room to reset.
        """
        # Reset short-term memory
        if room_id in self.conversation_histories:
            del self.conversation_histories[room_id]
        
        # Reset long-term memory
        self.collection.delete(where={"room_id": room_id})
        LOGGER.info(f"Successfully reset all memory for room {room_id}.")


