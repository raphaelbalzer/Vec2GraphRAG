import sys
from pathlib import Path

root_path = Path(__file__).resolve().parent.parent
if str(root_path) not in sys.path:
    sys.path.insert(0, str(root_path))

from main import get_rag_response

import streamlit as st
import time
import json
from streamlit_cookies_manager import EncryptedCookieManager


st.set_page_config(page_title="Chat", page_icon=":material/chat_bubble:")
stream_timer = 0.05
BG_FILE = Path(".streamlit/background.png")
avatars = {"user": ":material/person:", "assistant": ":material/smart_toy:"}

# Initialize cookies manager for chat history
cookies = EncryptedCookieManager(
    prefix="userchat_",
    password="jgtdzu5uj5ru645ik57u"
)
if not cookies.ready():
    st.stop()

def disable():
    _ = """
    Sets the assistant to busy.

    Used to disable the chat input on submit until the assistant is done responding.
    """
    st.session_state.assistant_busy = True

def save_history_cookie():
    _ = """
    Saves the chat history to cookie.
    """
    cookies["chat_history"] = json.dumps(st.session_state.history)
    cookies.save()

# Initialize session-state defaults
if "history" not in st.session_state:
    history_cookie = cookies.get("chat_history", "[]")
    try:
        st.session_state.history = json.loads(history_cookie)
    except json.JSONDecodeError:
        st.session_state.history = []
if "assistant_busy" not in st.session_state:
    st.session_state.assistant_busy = False

# Display chat messages from history on app rerun
for message in st.session_state.history:
    with st.chat_message(message["role"], avatar=avatars.get(message["role"])):
        st.markdown(message["content"])

# React to user input
if prompt := st.chat_input("Was möchtest du wissen?", disabled=st.session_state.assistant_busy, on_submit=disable):
    # Display user message in chat message container
    with st.chat_message("user", avatar=avatars["user"]):
        st.markdown(prompt)
    # Add user message to chat history
    st.session_state.history.append({"role": "user", "content": prompt})

    # Display temporary placeholder bubble with spinner
    thinking_placeholder = st.empty()
    with thinking_placeholder.container():
        with st.chat_message("assistant", avatar=avatars["assistant"]):
            with st.spinner("Denke nach..."):
                # We send history EXCEPT the last message (because the prompt builder adds the current query itself)
                history_for_llm = st.session_state.history[:-1]
                response = get_rag_response(prompt, chat_history=history_for_llm)

    # Remove the temporary bubble
    thinking_placeholder.empty()

    # Stream Assistant Response
    with st.chat_message("assistant", avatar=avatars["assistant"]):
        message_placeholder = st.empty()
        full_response = ""
        for chunk in response.split(" "):
            full_response += chunk + " "
            time.sleep(stream_timer)
            # Add a blinking cursor to simulate typing
            message_placeholder.markdown(full_response + "▌")
        message_placeholder.markdown(full_response)

    # Add assistant response to chat history
    st.session_state.history.append({"role": "assistant", "content": response})
    save_history_cookie()

    # Re-enable chat_input box
    st.session_state.assistant_busy = False
    st.rerun()

with st.sidebar: 
    if st.button("Chat-Verlauf löschen"):
        st.session_state.history = []
        cookies["chat_history"] = "[]"
        cookies.save()
        