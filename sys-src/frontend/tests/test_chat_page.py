# unittest.mock was implemented with Sonnet 4.5
# This file was refactored by Sonnet 4.5
from streamlit.testing.v1 import AppTest
from unittest.mock import patch, MagicMock
import json

class TestChatPageInitialization:
    """Test suite for chat page initialization"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_page_loads_successfully(self, mock_cookie_class):
        """Test that the chat page loads without exceptions"""
        # Mock the cookie manager to always be ready
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.get.return_value = "[]"
        mock_cookie_class.return_value = mock_cookies
        
        at = AppTest.from_file("chat_page.py")
        at.run()
        assert not at.exception
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_session_state_initialized(self, mock_cookie_class):
        """Test that session state is properly initialized"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.get.return_value = "[]"
        mock_cookie_class.return_value = mock_cookies
        
        at = AppTest.from_file("chat_page.py")
        at.run()
        
        # Session state should have history and assistant_busy
        assert "history" in at.session_state
        assert "assistant_busy" in at.session_state
        assert at.session_state.history == []
        assert not at.session_state.assistant_busy

    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_chat_page_renders(self, mock_cookie_class):
        """Test that chat input is displayed"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.get.return_value = "[]"
        mock_cookie_class.return_value = mock_cookies
        
        at = AppTest.from_file("chat_page.py")
        at.run()

        assert at.chat_input[0].placeholder == "Was möchtest du wissen?"


class TestChatHistory:
    """Test suite for chat history functionality"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_load_empty_history(self, mock_cookie_class):
        """Test loading empty chat history from cookies"""
        mock_cookie_class.return_value = MagicMock(
            ready=lambda: True, 
            get=lambda x, y: "[]"
        )
        
        at = AppTest.from_file("chat_page.py")
        at.run()
        
        assert at.session_state.history == []
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_load_existing_history(self, mock_cookie_class):
        """Test loading existing chat history from cookies"""
        history_data = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there!"}
        ]
        mock_cookie_class.return_value = MagicMock(
            ready=lambda: True,
            get=lambda x, y: json.dumps(history_data)
        )
        
        at = AppTest.from_file("chat_page.py")
        at.run()
        
        assert len(at.session_state.history) == 2
        assert at.session_state.history[0]["role"] == "user"
        assert at.session_state.history[1]["role"] == "assistant"
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_invalid_json_history(self, mock_cookie_class):
        """Test handling of invalid JSON in chat history"""
        mock_cookie_class.return_value = MagicMock(
            ready=lambda: True,
            get=lambda x, y: "invalid json"
        )
        
        at = AppTest.from_file("chat_page.py")
        at.run()
        
        # Should fall back to empty list
        assert at.session_state.history == []


class TestChatInput:
    """Test suite for chat input and response"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    @patch('time.sleep')  # Mock time.sleep to avoid timeout
    def test_send_message(self, mock_sleep, mock_cookie_class):
        """Test sending a message"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.get.return_value = "[]"
        mock_cookies.__setitem__ = MagicMock()
        mock_cookies.save = MagicMock()
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("chat_page.py")
        at.run()
        
        at.chat_input[0].set_value("Test message").run()
        
        # Check that message was added to history
        assert len(at.session_state.history) == 2
        assert at.session_state.history[0]["role"] == "user"
        assert at.session_state.history[0]["content"] == "Test message"
        assert at.session_state.history[1]["role"] == "assistant"
        assert not at.session_state.assistant_busy
        assert not at.chat_input[0].disabled

    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_chat_input_disabled_when_busy(self, mock_cookie_class):
        """Test that chat input is disabled when assistant is busy"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.get.return_value = "[]"
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("chat_page.py")
        at.session_state.assistant_busy = True
        at.run()
        
        # Chat input should be disabled
        assert at.chat_input[0].disabled