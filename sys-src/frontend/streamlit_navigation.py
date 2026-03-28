import streamlit as st
from pathlib import Path
import base64


BG_FILE = Path(".streamlit/background.png")

def set_sidebar_title(title: str):
    st.markdown(
        f"""
        <style>
            [data-testid="stSidebarNav"]::before {{
                content: "{title}";
                font-size: 30px;
            }}
        </style>
        """,
        unsafe_allow_html=True,
    )

def load_background():
    if BG_FILE.exists():
        with open(BG_FILE, "rb") as f:
            encoded = base64.b64encode(f.read()).decode()
        st.markdown(
            f"""
            <style>
            .stApp {{
                background-image: url("data:image/png;base64,{encoded}");
                background-size: cover;
                background-position: center;
                background-repeat: no-repeat;
            }}
            </style>
            """,
            unsafe_allow_html=True
        )

set_sidebar_title("Vec2GraphRAG")
load_background()

# Define the pages
chat = st.Page("chat_page.py", title="Chat", icon=":material/chat_bubble:")
upload = st.Page("upload_page.py", title="Informationen hinzufügen", icon=":material/database:")
settings = st.Page("settings_page.py", title="Einstellungen", icon=":material/settings:")

# Set up navigation
pg = st.navigation([chat, upload, settings])

# Run the selected page
pg.run()
