# unittest.mock was implemented with Sonnet 4.5
# This file was refactored by Sonnet 4.5
from streamlit.testing.v1 import AppTest
from unittest.mock import patch, MagicMock

class TestSettingsPageInitialization:
    """Test initial page state and rendering"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_page_loads_successfully(self, mock_cookie_class):
        """Test that settings page app runs without exceptions"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        assert not at.exception

    @patch("pathlib.Path.exists", return_value=False)
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_settings_page_renders(self, mock_cookie_class, mock_exists):
        """Page renders correctly"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()

        assert at.title[0].value == "Einstellungen"
        assert at.selectbox[0].label == "Theme"
        assert at.selectbox[0].value == "Hell"
        assert at.selectbox[1].label == "Textgröße"
        assert at.selectbox[1].value == "klein"
        assert at.selectbox[2].label == "Schriftfamilie"
        assert at.selectbox[2].value == "Sans Serif"
        assert at.button[0].label == "Chat-Verlauf löschen"
        assert at.button[1].label == "Hintergrundbild entfernen"


class TestThemeSelection:
    """Test theme selection functionality"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_theme_options_available(self, mock_cookie_class):
        """Test that all theme options are available"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        theme_selectbox = at.selectbox[0]
        expected_themes = ["Hell", "Dunkel", "Himmel", "Minze", "Sonnenuntergang", "Matrix"]
        
        # Options should include all expected themes
        assert all(theme in theme_selectbox.options for theme in expected_themes)
    
    @patch("pathlib.Path.exists", return_value=False)
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_change_theme(self, mock_cookie_class, mock_exists):
        """Test changing theme"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        at.selectbox[0].set_value("Dunkel").run()
        
        # Should show info message about reloading
        assert at.info[0].value == "Einstellungen wurden aktualisiert. Bitte die Seite neu laden, damit Änderungen wirksam werden."


class TestTextSizeSelection:
    """Test text size selection functionality"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_text_size_options(self, mock_cookie_class):
        """Test that all text size options are available"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        text_size_selectbox = at.selectbox[1]

        expected_sizes = ["klein", "mittel", "groß"]
        assert all(size in text_size_selectbox.options for size in expected_sizes)
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_change_text_size(self, mock_cookie_class):
        """Test changing text size"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        at.selectbox[1].set_value("groß").run()
        
        # Should show info message
        assert at.info[0].value == "Einstellungen wurden aktualisiert. Bitte die Seite neu laden, damit Änderungen wirksam werden."


class TestFontFamilySelection:
    """Test font family selection functionality"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_font_family_options(self, mock_cookie_class):
        """Test that all font family options are available"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        font_selectbox = at.selectbox[2]
        
        expected_fonts = ["Sans Serif", "Serif", "Monospace", "Comic", "Courier"]
        assert all(font in font_selectbox.options for font in expected_fonts)
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_change_font_family(self, mock_cookie_class):
        """Test changing font family"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        at.selectbox[2].set_value("Monospace").run()
        
        # Should show info message
        assert at.info[0].value == "Einstellungen wurden aktualisiert. Bitte die Seite neu laden, damit Änderungen wirksam werden."


class TestChatHistoryDeletion:
    """Test chat history deletion functionality"""
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_delete_chat_history_button(self, mock_cookie_class):
        """Test clicking delete chat history button"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.__setitem__ = MagicMock()
        mock_cookies.save = MagicMock()
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        
        at.session_state.history = [
            {"role": "user", "content": "Test message 1"},
            {"role": "assistant", "content": "Test response 1"}
        ]
        
        at.run()
        
        delete_buttons = [b for b in at.button if "Chat-Verlauf löschen" in b.label]
        delete_buttons[0].click().run()
        
        assert at.session_state.history == []
        assert at.success[0].value == "Chat-Verlauf wurde gelöscht."
    
    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_delete_empty_chat_history(self, mock_cookie_class):
        """Test deleting when history is already empty"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookies.__setitem__ = MagicMock()
        mock_cookies.save = MagicMock()
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.session_state.history = []
        at.run()
        
        delete_buttons = [b for b in at.button if "Chat-Verlauf löschen" in b.label]
        delete_buttons[0].click().run()
        
        assert at.session_state.history == []


class TestBackgroundImageManagement:
    """Test background image upload and removal"""

    @patch('streamlit_cookies_manager.EncryptedCookieManager')
    def test_remove_background_image_when_none_exists(self, mock_cookie_class):
        """Test removing background when none exists"""
        mock_cookies = MagicMock()
        mock_cookies.ready.return_value = True
        mock_cookie_class.return_value = mock_cookies

        at = AppTest.from_file("settings_page.py")
        at.run()
        
        # Click remove button
        remove_buttons = [b for b in at.button if "Hintergrundbild entfernen" in b.label]
        remove_buttons[0].click().run()
        
        assert at.info[0].value == "Es ist kein Hintergrundbild vorhanden."