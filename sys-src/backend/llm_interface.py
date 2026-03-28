import logging
import sys
import requests
from openai import OpenAI

# For debugging we use a logger
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


class LLMInterface:
    """Manages the connection and interaction with a self-hosted LLM via an OpenAI-compatible API.

    This class handles the initialization of the client, connection health checks,
    automatic model fetching, and (basic) stateful chat interactions if allowed.
    """
    def __init__(self, host: str, port: str, embedding_port: str = None, embedding_host: str= None, https: bool = False):
        """Initializes the LLM interface with connection details.

        IMPORTANT: We use the v1 interface to communicate with the LLM Server.

        Args:
            host (str): The hostname or IP address of the LLM server, e.g. 'localhost' or xxx.xxx.xxx.xxx
            port (str): The port number the server is listening on.
            https (bool, optional): If True, uses a secure HTTPS connection (requires valid TLS).
                                    Defaults to False (HTTP).
        """
        self.base_url = None

        embed_p = embedding_port if embedding_port else port
        emb_host = embedding_host if embedding_host else host
        if https:
            # If we want to use https our sever needs a valid TLS certificate
            self.base_url = f"https://{host}:{port}"
            self.embed_base_url = f"https://{emb_host}:{embed_p}"
        else:
            # We can also use an unsecure connection, if we trust the network
            self.base_url = f"http://{host}:{port}"
            self.embed_base_url = f"http://{emb_host}:{embed_p}"

        self.model = None
        self.embed_model = None
        self.chat_history = []

        self.client = OpenAI(base_url=f"{self.base_url}/v1", api_key="EMPTY")
        self.embed_client = OpenAI(base_url=f"{self.embed_base_url}/v1", api_key="EMPTY")

    def up(self) -> bool:
        """Checks if the server is reachable via the health endpoint.

        This is useful for verifying connectivity before attempting to fetch models
        or start a chat session.

        Returns:
            bool: True if the server returns a 200 OK status, False otherwise.
        """
        try:
            chat_ok = False
            embed_ok = False

            # Check Chat Server
            try:
                if requests.get(f"{self.base_url}/health", timeout=2).status_code == 200:
                    chat_ok = True
            except:
                logger.error(f"Chat Server ({self.base_url}) is down.")

            # Check Embedding Server
            try:
                if requests.get(f"{self.embed_base_url}/health", timeout=2).status_code == 200:
                    embed_ok = True
            except:
                logger.warning(f"Embedding Server ({self.embed_base_url}) is down.")

            return chat_ok and embed_ok

        except requests.exceptions.ConnectionError:
            logger.error("Connection refused. Is the docker container running?")
            return False
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False

    def fetch_model(self) -> str | None:
        """Retrieves the list of hosted models and selects the first one.

        This method updates the instance's `model` attribute automatically.

        Returns:
            str | None: The ID of the fetched model if successful, None otherwise.
        """
        # 1. Fetch Chat Model
        try:
            models = self.client.models.list()
            if models.data:
                self.model = models.data[0].id
                logger.info(f"Chat Model set to: {self.model}")
        except Exception as e:
            logger.error(f"Failed to fetch chat model: {e}")

        # 2. Fetch Embedding Model
        try:
            models = self.embed_client.models.list()
            if models.data:
                self.embed_model = models.data[0].id
                logger.info(f"Embedding Model set to: {self.embed_model}")
        except Exception as e:
            logger.error(f"Failed to fetch embedding model: {e}")

        return self.model

    def chat(self, message: str, system_message: str = None, temperature: float = 0.7, role: str = "user",
             use_history: bool = False, history_override: list = None, maximum_tokens: int = 500):
        """
        Sends a message to the LLM.
        If history_override is provided, it uses that list as the conversation context.
        """
        if not self.model:
            self.fetch_model()
            if not self.model: return None

        # Determine which history to use
        current_history = history_override if history_override is not None else self.chat_history

        messages_payload = []
        if system_message:
            messages_payload.append({'role': 'system', 'content': system_message})

        if use_history or history_override is not None:
            # If we have a system message and history is empty, add system message to history
            if system_message and len(current_history) == 0:
                current_history.append({'role': 'system', 'content': system_message})

            # Combine history with the current message
            messages_payload = current_history + [{'role': role, 'content': message}]
        else:
            messages_payload.append({'role': role, 'content': message})

        try:
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=messages_payload,
                temperature=float(temperature),
                max_tokens=maximum_tokens,
            )

            # Convert Pydantic object to dict and extract our response
            response_dict = completion.model_dump()
            bot_message = completion.choices[0].message.content

            if use_history and history_override is None:
                self.chat_history.append({'role': role, 'content': message})
                self.chat_history.append({'role': 'assistant', 'content': bot_message})
                # Log token usage
                total_tokens = response_dict.get('usage', {}).get('total_tokens', 0)
                logger.debug(f"Session tokens used: {total_tokens}")

            return response_dict

        except Exception as e:
            logger.error(f"Chat completion failed: {e}")
            return None

    def embed_text(self, text: str) -> list[float] | None:
        """Generates an embedding vector for the given text.

        Args:
            text (str): The input text to convert into a vector.

        Returns:
            list[float] | None: The embedding vector (list of floats) if successful, None otherwise.
        """
        result_batch = self.embed_batch([text])

        if result_batch:
            return result_batch[0]
        return None

    def embed_batch(self, texts: list[str]) -> list[list[float]] | None:
        """Generates embedding vectors for a batch of texts.

        Args:
            texts (list[str]): A list of input texts to convert into vectors.
            
        Returns:
            list[list[float]] | None: A list of embedding vectors (each a list of floats) if successful, None otherwise.
        """
        if not self.embed_model:
            self.fetch_model()
            if not self.embed_model:
                logger.error("No embedding model available.")
                return None

        try:            
            # Use the dedicated embedding client
            response = self.embed_client.embeddings.create(
                model=self.embed_model,
                input=texts,
                encoding_format="float"
            )
            return [data.embedding for data in response.data]

        except Exception as e:
            logger.error(f"Embedding failed: {e}")
            return None

# Note that the docstrings were auto generated with Gemini (and slightly adjusted)
