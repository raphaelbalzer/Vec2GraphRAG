import unittest
import logging
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from llm_interface import LLMInterface

# ==========================================
#        USER CONFIGURATION SECTION
# ==========================================
LIVE_HOST = "localhost"
LIVE_CHAT_PORT = "8000"
LIVE_EMBED_PORT = "8001"
IS_HTTPS = False

# A port where NOTHING is running (to test connection failure)
BAD_PORT = "9999"

# Test Inputs
TEST_PROMPT = "What is the capital of France?"
TEST_EMBEDDING_INPUT = "This is a test sentence for vector embedding."


# ==========================================


class TestLiveLLMInterface(unittest.TestCase):
    """
    Integration tests running against a LIVE server (Dual Port Setup).
    """

    @classmethod
    def setUpClass(cls):
        """Set up logging to see what's happening during tests."""
        logging.getLogger("llm_interface").setLevel(logging.INFO)

    def setUp(self):
        """Create a fresh instance for every test with BOTH ports configured."""
        self.llm = LLMInterface(
            host=LIVE_HOST,
            port=LIVE_CHAT_PORT,
            embedding_port=LIVE_EMBED_PORT,
            https=IS_HTTPS
        )

    def test_01_connection_success(self):
        """Test if we can connect to BOTH live servers."""
        print(f"\n[Test] Connecting to Chat:{LIVE_CHAT_PORT} and Embed:{LIVE_EMBED_PORT}...")
        is_up = self.llm.up()
        self.assertTrue(is_up, "Could not connect. Are BOTH docker containers running?")

    def test_02_connection_failure_handling(self):
        """Test how the class handles if the Main Chat server is down."""
        print(f"\n[Test] Attempting connection to bad port {BAD_PORT}...")
        # configure with a bad chat port
        bad_llm = LLMInterface(
            host=LIVE_HOST,
            port=BAD_PORT,
            embedding_port=LIVE_EMBED_PORT,
            https=IS_HTTPS
        )

        # Should return False because one of the services is down
        is_up = bad_llm.up()
        self.assertFalse(is_up, "Should return False when Chat server is down.")
        self.assertIsNone(bad_llm.model, "Chat model should be None if port is wrong.")

    def test_03_auto_model_fetch_and_chat(self):
        """Test that the chat function automatically fetches the model if not set."""
        print("\n[Test] Testing Auto-Fetch and Chat...")
        self.assertIsNone(self.llm.model)

        response = self.llm.chat(TEST_PROMPT)

        # Check if Chat model was set
        self.assertIsNotNone(self.llm.model, "Chat Model should have been auto-fetched.")

        # Check response validity
        self.assertIsNotNone(response, "Chat response should not be None.")
        self.assertIn('choices', response)
        content = response['choices'][0]['message']['content']
        print(f"    > LLM Answer: {content[:50]}...")
        self.assertGreater(len(content), 0)

    def test_04_chat_history_state(self):
        """Test that use_history=True correctly remembers context."""
        print("\n[Test] Testing Conversation History...")

        # 1. First message
        self.llm.chat("My name is PyTest.", use_history=True)
        self.assertEqual(len(self.llm.chat_history), 2)

        # 2. Second message
        self.llm.chat("What is my name?", use_history=True)
        self.assertEqual(len(self.llm.chat_history), 4)

        last_response = self.llm.chat_history[-1]['content']
        print(f"    > History Response: {last_response}")

    def test_05_chat_stateless(self):
        """Test that use_history=False DOES NOT add to history."""
        print("\n[Test] Testing Stateless Chat...")
        self.llm.fetch_model()
        self.llm.chat("Hello", use_history=False)
        self.assertEqual(len(self.llm.chat_history), 0)

    def test_06_input_validation(self):
        """Test validation raises errors locally."""
        print("\n[Test] Testing Input Validation...")
        with self.assertRaises(ValueError):
            self.llm.chat("Hi", role="invalid_role")
        with self.assertRaises(TypeError):
            self.llm.chat("Hi", temperature="String")

    def test_07_embedding_generation(self):
        """Test the generation of embeddings."""
        print("\n[Test] Testing Embedding Generation...")

        # Explicit fetch first
        self.llm.fetch_model()

        vector = self.llm.embed_text(TEST_EMBEDDING_INPUT)

        if vector is None:
            self.fail("Embedding returned None. Check if TEI container is running on 8001.")
        else:
            self.assertIsInstance(vector, list)
            self.assertIsInstance(vector[0], float)
            print(f"    > Vector Dimension: {len(vector)}")
            print(f"    > First 5 values: {vector[:5]}")
            self.assertGreater(len(vector), 0)

    def test_08_embedding_auto_fetch(self):
        """Test that embedding function also auto-fetches model if missing."""
        print("\n[Test] Testing Embedding Auto-Fetch...")

        # Fresh instance with NO models loaded
        new_llm = LLMInterface(
            host=LIVE_HOST,
            port=LIVE_CHAT_PORT,
            embedding_port=LIVE_EMBED_PORT,
            https=IS_HTTPS
        )

        vector = new_llm.embed_text("Auto fetch test")

        if vector:
            # We specifically check embed_model here
            self.assertIsNotNone(new_llm.embed_model, "Embedding Model ID should be set.")
            self.assertGreater(len(vector), 0)
            print(f"    > Embed Model Used: {new_llm.embed_model}")
        else:
            self.fail("Auto-fetch failed for embeddings.")


if __name__ == '__main__':
    unittest.main(verbosity=2)