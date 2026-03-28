from streamlit.testing.v1 import AppTest

class TestUploadPageInitialization:
    """Test navigation page initialization"""
    
    def test_page_loads_successfully(self):
        """Test that navigation file runs without exceptions"""
        at = AppTest.from_file("streamlit_navigation.py")
        at.run()
        assert not at.exception
