# unittest.mock was implemented with Sonnet 4.5
# This file was refactored by Sonnet 4.5
from streamlit.testing.v1 import AppTest
from unittest.mock import patch

class TestUploadPageInitialization:
    """Test initial page state and rendering"""
    
    def test_page_loads_successfully(self):
        """Test that upload page runs without exceptions"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        assert not at.exception

    def test_session_state_initialized(self):
        """Test that the session state is initialized correctly"""
        at = AppTest.from_file("upload_page.py").run()

        assert "processing" in at.session_state
        assert "message" in at.session_state
        assert "type" in at.session_state
        assert at.session_state.processing == False
        assert at.session_state.message == ""
        assert at.session_state.type == ""


    def test_settings_page_renders(self):
        """Page renders correctly"""
        at = AppTest.from_file("upload_page.py").run()

        assert at.title[0].value == "Hinzufügen neuer Informationen"
        assert at.selectbox[0].label == "Eingabeform auswählen:"
        assert at.selectbox[0].value == "Cypher"


class TestCypherForm:
    """Test Cypher query form functionality"""
    
    def test_cypher_form_elements_present(self):
        """Test that Cypher form elements are displayed"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        assert at.text_area[0].label == "Cypher"
        assert at.button[0].label == "Absenden"
    
    def test_cypher_form_empty_submission(self):
        """Test submitting empty Cypher query"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        
        at.button[0].click().run()
        
        # Check for error message
        assert at.session_state.type == "error"
        assert at.session_state.message == "Eingabe darf nicht leer sein."
        assert at.error[0].value == "Eingabe darf nicht leer sein."
    
    def test_cypher_form_forbidden_delete_query(self):
        """Test that database deletion query is blocked"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        
        at.text_area[0].input("MATCH (n) DETACH DELETE n").run()
        at.button[0].click().run()
        
        # Check for error message
        assert at.session_state.type == "error"
        assert at.session_state.message == "Das Löschen der gesamten Datenbank ist nicht gestattet."
        assert at.error[0].value == "Das Löschen der gesamten Datenbank ist nicht gestattet."
    
    @patch('time.sleep')  # Mock time.sleep to avoid timeout
    def test_cypher_form_valid_submission(self, mock_sleep):
        """Test submitting valid Cypher query"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        
        at.text_area[0].input("MATCH (n:Person {name:'Anna'}) RETURN n").run()
        at.button[0].click().run()
        
        # Check for success message
        assert at.session_state.type == "success"
        assert at.success[0].value == "Abfrage wurde erfolgreich verarbeitet."

    def test_cypher_form_disabled_when_processing(self):
        """Test that form is disabled during processing"""
        at = AppTest.from_file("upload_page.py")
        at.session_state.processing = True
        at.run()
                
        # After processing completes, should be enabled again
        assert at.button[0].disabled


class TestRawTextForm:
    """Test raw text form functionality"""
    
    def test_raw_text_form_selection(self):
        """Test switching to Fließtext form"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        
        at.selectbox[0].set_value("Fließtext").run()
        
        # Check that text area is present
        assert at.selectbox[0].value == "Fließtext"
        assert at.text_area[0].label == "Fließtext"

    
    def test_raw_text_empty_submission(self):
        """Test submitting empty text"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        
        at.selectbox[0].set_value("Fließtext").run()
        at.button[0].click().run()
        
        # Check for error message
        assert at.session_state.type == "error"
        assert at.session_state.message == "Eingabe darf nicht leer sein."
        assert at.error[0].value == "Eingabe darf nicht leer sein."
    
    def test_raw_text_form_disabled_when_processing(self):
        """Test that text form submit button is disabled during processing"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        at.selectbox[0].set_value("Fließtext").run()
        at.session_state.processing = True
        at.run()
        
        assert at.button[0].disabled


class TestFileUploadForm:
    """Test file upload form functionality"""
       
    def test_file_upload_no_file(self):
        """Test submitting without selecting a file"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        
        at.selectbox[0].set_value("Datei Hochladen").run()
        at.button[0].click().run()
        
        # Check for error message
        assert at.session_state.type == "error"
        assert at.session_state.message == "Keine Datei ausgewählt."
        assert at.error[0].value == "Keine Datei ausgewählt."


class TestSelectbox:
    """Test that form selection works correctly"""
    
    def test_selectbox_options(self):
        """Test that all form options are available"""
        at = AppTest.from_file("upload_page.py").run()

        assert "Cypher" in at.selectbox[0].options
        assert "Fließtext" in at.selectbox[0].options
        assert "Datei Hochladen" in at.selectbox[0].options


    def test_confirmation_reset_on_form_change(self):
        """Test that confirmation messages are cleared when changing forms"""
        at = AppTest.from_file("upload_page.py")
        at.run()
        at.session_state.type = "success"
        at.session_state.message = "Success message"
        at.selectbox[0].set_value("Fließtext").run()

        # Message should be cleared
        assert at.session_state.type == ""
        assert at.session_state.message == ""
    
    def test_selectbox_disabled_when_processing(self):
        """Test that selectbox is disabled during processing"""
        at = AppTest.from_file("upload_page.py")
        at.session_state.processing = True
        at.run()

        assert at.selectbox[0].disabled


class TestConfirmationMessages:
    """Test confirmation message management"""
    
    def test_error_message_displayed(self):
        """Test that error messages are displayed"""
        at = AppTest.from_file("upload_page.py")
        at.session_state.type = "error"
        at.session_state.message = "Error message"
        at.run()

        assert at.session_state.type == "error"
        assert at.session_state.message == "Error message"
        assert at.error[0].value == "Error message"

    def test_success_message_displayed(self):
        """Test that success messages are displayed"""
        at = AppTest.from_file("upload_page.py")
        at.session_state.type = "success"
        at.session_state.message = "Success message"
        at.run()

        assert at.session_state.type == "success"
        assert at.session_state.message == "Success message"
        assert at.success[0].value == "Success message"