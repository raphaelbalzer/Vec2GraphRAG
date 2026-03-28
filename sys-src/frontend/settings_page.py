#This file was refactored by GPT-5
import streamlit as st
import toml
from pathlib import Path
import base64
from streamlit_cookies_manager import EncryptedCookieManager

st.set_page_config(page_title="Einstellungen", page_icon=":material/settings:")

CONFIG_FILE = Path(".streamlit/config.toml")
BG_FILE = Path(".streamlit/background.png")

# Initialize cookies manager for chat history
cookies = EncryptedCookieManager(
    prefix="userchat_",
    password="jgtdzu5uj5ru645ik57u"
)
if not cookies.ready():
    st.stop()

# Load current theme
if CONFIG_FILE.exists():
    config = toml.load(CONFIG_FILE)
else:
    config = {}

theme_config = config.get("theme", {})

TEXT_SIZES = {
    "klein": 16,
    "mittel": 18,
    "groß": 20,
}

FONT_FAMILIES = {
    "Sans Serif": "sans serif",
    "Serif": "serif",
    "Monospace": "monospace",
    "Comic": "cursive",
    "Courier": "Courier New",
}

THEMES = {
    "light": {"base": "light"},
    "dark": {"base": "dark"},
    "sky": {
        "primaryColor": "#a8c5ff",
        "backgroundColor": "#f5faff",
        "secondaryBackgroundColor": "#f0f4ff",
        "textColor": "#2c2c2c",
    },
    "mint": {
        "primaryColor": "#a6f4d5",
        "backgroundColor": "#f0fff6",
        "secondaryBackgroundColor": "#e0f9eb",
        "textColor": "#1f2c1f",
    },
    "sunset": {
        "primaryColor": "#ffb47c",
        "backgroundColor": "#fff5f0",
        "secondaryBackgroundColor": "#ffe7d6",
        "textColor": "#3a1f0b",
    },
    "matrix": {
        "primaryColor": "#00FF41",
        "backgroundColor": "#0D0208",
        "secondaryBackgroundColor": "#030303",
        "textColor": "#00FF41",
    },
}

LABELS = {
    "Hell": "light",
    "Dunkel": "dark",
    "Himmel": "sky",
    "Minze": "mint",
    "Sonnenuntergang": "sunset",
    "Matrix": "matrix",
}

# Inverse mapping to determine the correct default selection
inverse_labels = {v: k for k, v in LABELS.items()}
choices = list(LABELS.keys())

# Set current font size
current_font_size = theme_config.get("baseFontSize", 16)
size_labels = list(TEXT_SIZES.keys())
default_index = size_labels.index(
    next((k for k, v in TEXT_SIZES.items() if v == current_font_size), 0)
)

# Set current font family
current_font = theme_config.get("font", "sans serif")
font_labels = list(FONT_FAMILIES.keys())
default_font_index = font_labels.index(
    next((k for k, v in FONT_FAMILIES.items() if v == current_font), 0)
)

# Set current_theme_key
current_theme_key = None
for key, theme in THEMES.items():
    if all(theme_config.get(k) == v for k, v in theme.items()):
        current_theme_key = key
        break

# Theme Fallback
if current_theme_key is None:
    current_theme_key = "light"

st.title("Einstellungen")

# Theme Dropdown
selected_label = st.selectbox(
    "Theme",
    choices,
    index=choices.index(inverse_labels.get(current_theme_key, "Hell"))
)
selected_key = LABELS[selected_label]

# Font Size Dropdown
selected_size_label = st.selectbox("Textgröße", size_labels, index=default_index)
selected_size_value = TEXT_SIZES[selected_size_label]

# Font Family Dropdown
selected_font_label = st.selectbox("Schriftfamilie", font_labels, index=default_font_index)
selected_font_value = FONT_FAMILIES[selected_font_label]

# Delete History Button
if st.button("Chat-Verlauf löschen"):
    # Clear in memory
    st.session_state.history = []

    # Clear cookie
    cookies["chat_history"] = "[]"
    cookies.save()

    st.success("Chat-Verlauf wurde gelöscht.")

update_needed = False

# Custom Background Image Uploader
uploaded_file = st.file_uploader("Hintergrundbild hochladen", type=["png", "jpg", "jpeg", "gif"])
if uploaded_file is not None:
    # save file
    BG_FILE.parent.mkdir(exist_ok=True)
    with open(BG_FILE, "wb") as f:
        f.write(uploaded_file.getbuffer())
    
    # Show Background
    encoded = base64.b64encode(uploaded_file.read()).decode()
    st.success("Hintergrundbild wurde aktualisiert. Bitte die Seite neu laden, um es zu sehen.")

# --- Hintergrundbild löschen ---
if st.button("Hintergrundbild entfernen"):
    if BG_FILE.exists():
        BG_FILE.unlink()
        st.success("Hintergrundbild wurde entfernt. Bitte die Seite neu laden.")
    else:
        st.info("Es ist kein Hintergrundbild vorhanden.")



# Update theme
if selected_key != current_theme_key:
    new_theme = THEMES[selected_key].copy()
    
    if selected_key in ["light", "dark"]:
        # Base für standard Themes setzen
        new_theme["base"] = selected_key
    else:
        # Base entfernen für Custom-Themes
        new_theme.pop("base", None)
    
    theme_config.clear()
    theme_config.update(new_theme)
    update_needed = True

# Update font size
if theme_config.get("baseFontSize") != selected_size_value:
    theme_config["baseFontSize"] = selected_size_value
    update_needed = True

# Update font family
if theme_config.get("font") != selected_font_value:
    theme_config["font"] = selected_font_value
    update_needed = True

# Update config
if update_needed:
    config["theme"] = theme_config
    CONFIG_FILE.parent.mkdir(exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        toml.dump(config, f)
    st.info("Einstellungen wurden aktualisiert. Bitte die Seite neu laden, damit Änderungen wirksam werden.")