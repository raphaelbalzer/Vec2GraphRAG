import sys
from pathlib import Path

root_path = Path(__file__).resolve().parent.parent
if str(root_path) not in sys.path:
    sys.path.append(str(root_path))

import streamlit as st
import time
from pathlib import Path
import base64
from main import ingest_text, ingest_wikipedia_category, run_custom_cypher, clear_database

st.set_page_config(page_title="Datenbank", page_icon=":material/database:")

BG_FILE = Path(".streamlit/background.png")


def disable():
    """Sets processing to True."""
    st.session_state.processing = True


def reset_confirmation():
    """Resets session_state.type and session_state.message."""
    st.session_state.type = ""
    st.session_state.message = ""


# Initialize session-state defaults
if "processing" not in st.session_state:
    st.session_state.processing = False
if "message" not in st.session_state:
    st.session_state.message = ""
if "type" not in st.session_state:
    st.session_state.type = ""
if "wiki_user_val" not in st.session_state:
    st.session_state.wiki_user_val = ""
if "wiki_pw_val" not in st.session_state:
    st.session_state.wiki_pw_val = ""

st.title("Hinzufügen neuer Informationen")


# Dropdown to select form
form_choice = st.selectbox(
    "Eingabeform auswählen:",
    ("Fließtext", "Datei Hochladen", "Wikipedia Import"), # "Cypher",
    disabled=st.session_state.processing,
    on_change=reset_confirmation
)

# Verpflichtendes Quellen-Feld
if form_choice != "Wikipedia Import":
    user_source_name = st.text_input(
        "Name der Quelle (verpflichtend)",
        placeholder="z.B. Handbuch_Projekt_XY_V1.pdf",
        help="Dieser Name wird im Chat als Quellenangabe angezeigt."
    )
# -----------------------------
# Cypher Form
# -----------------------------
if form_choice == "Cypher":
    with st.form("cypher_form"):
        cypher_query = st.text_area(
            "Cypher",
            height=55,
            placeholder="Beispiel: \n" \
                        "CREATE (n:Person {name: 'Alice'})"
        )
        submit_cypher = st.form_submit_button("Absenden", disabled=st.session_state.processing, on_click=disable)

    if submit_cypher:
        cleaned = cypher_query.strip().lower()
        match cleaned:
            case "":
                st.session_state.type = "error"
                st.session_state.message = "Eingabe darf nicht leer sein."
            case "match (n) detach delete n":
                st.session_state.type = "error"
                st.session_state.message = "Das Löschen der gesamten Datenbank ist nicht gestattet."
            case _:
                with st.spinner("Abfrage wird verarbeitet..."):
                    try:
                        # Execute real Cypher
                        run_custom_cypher(cypher_query)
                        st.session_state.type = "success"
                        st.session_state.message = "Abfrage wurde erfolgreich verarbeitet."
                    except Exception as e:
                        st.session_state.type = "error"
                        st.session_state.message = f"Error: {e}"
        st.session_state.processing = False
        st.rerun()

# -----------------------------
# Raw Text Form
# -----------------------------
if form_choice == "Fließtext":
    with st.form("text_form"):
        raw_text = st.text_area("Fließtext", placeholder="Text hier eingeben")
        submit_text = st.form_submit_button("Absenden", disabled=st.session_state.processing, on_click=disable)

    if submit_text:
        # Prüfung auf leere Quelle
        if not user_source_name.strip():
            st.session_state.type = "error"
            st.session_state.message = "Bitte geben Sie einen Namen für die Quelle an."
            st.session_state.processing = False
            st.rerun()
        elif not raw_text.strip():
            st.session_state.type = "error"
            st.session_state.message = "Eingabe darf nicht leer sein."
            st.session_state.processing = False
            st.rerun()
        else:
            with st.spinner("Vektorisierung läuft..."):
                try:
                    success = ingest_text(raw_text, user_source_name.strip())
                    st.session_state.type = "success"
                    st.session_state.message = "Text wurde erfolgreich gespeichert."
                except Exception as e:
                    st.session_state.type = "error"
                    st.session_state.message = f"Error: {e}"
            st.session_state.processing = False
            st.rerun()

# -----------------------------
# File Upload Form
# -----------------------------
if form_choice == "Datei Hochladen":
    with st.form("file_form"):
        uploaded_file = st.file_uploader("Wähle eine Datei", type=["txt", "csv", "json", "md"])
        submit_file = st.form_submit_button("Hochladen", disabled=st.session_state.processing, on_click=disable)

    if submit_file:
        if not user_source_name.strip():
            st.session_state.type = "error"
            st.session_state.message = "Bitte geben Sie einen Namen für die Quelle an."
            st.session_state.processing = False
            st.rerun()
        elif uploaded_file is None:
            st.session_state.type = "error"
            st.session_state.message = "Keine Datei ausgewählt."
            st.session_state.processing = False
            st.rerun()
        else:
            with st.spinner("Datei wird verarbeitet..."):
                try:
                    stringio = uploaded_file.getvalue().decode("utf-8")
                    success = ingest_text(stringio, user_source_name.strip())
                    st.session_state.type = "success"
                    st.session_state.message = f"Datei wurde als '{user_source_name}' gespeichert."
                except Exception as e:
                    st.session_state.type = "error"
                    st.session_state.message = f"Fehler: {e}"
        st.session_state.processing = False
        st.rerun()

# -----------------------------
# DB Import Form
# -----------------------------
if form_choice == "Datenbank Importieren":
    with st.form("file_form"):
        uploaded_file = st.file_uploader("Wähle eine Datei", type=[]) # TODO: type restriction; unsure which type is used
        submit_file = st.form_submit_button("Hochladen", disabled=st.session_state.processing, on_click=disable)

    if submit_file:
        if uploaded_file is None:
            st.session_state.type = "error"
            st.session_state.message = "Keine Datei ausgewählt."
            st.session_state.processing = False
            st.rerun()
        else:
            with st.spinner("Datei wird verarbeitet..."):
                try:
                    db_file = uploaded_file.getvalue()
                    # TODO: Backend Functionality
                    st.session_state.type = "success"
                    st.session_state.message = f"Datei wurde als '{user_source_name}' gespeichert."
                except Exception as e:
                    st.session_state.type = "error"
                    st.session_state.message = f"Fehler: {e}"
        st.session_state.processing = False
        st.rerun()
        
# -----------------------------
# Wikipedia Import Form
# -----------------------------
if form_choice == "Wikipedia Import":
    with st.form("wiki_form_stateless_plus"):
        col1, col2 = st.columns(2)
        with col1:
            api_user = st.text_input("Wikimedia Enterprise API Benutzername", value=st.session_state.wiki_user_val)
        with col2:
            api_key = st.text_input("Passwort", type="password", value=st.session_state.wiki_pw_val)
        
        wiki_category = st.text_input("Wikipedia Kategorie", placeholder="z.B. Maschinelles Lernen")
        
        # Optional Debug File Uploader
        debug_file = st.file_uploader("Debug: articles.json (optional)", type=["json"])
        
        submit_wiki = st.form_submit_button("Ingest starten", disabled=st.session_state.processing)

    if submit_wiki:
        is_debug_mode = debug_file is not None
        has_credentials = api_user and api_key
        if not is_debug_mode and not has_credentials:
            st.session_state.type = "error"
            st.session_state.message = "Für den Live-Import werden API Credentials benötigt!"
            st.session_state.processing = False
            st.rerun()

        if not wiki_category.strip():
            st.session_state.type = "error"
            st.session_state.message = "Bitte eine Kategorie angeben."
            st.session_state.processing = False
            st.rerun()
        else:
            if has_credentials:
                st.session_state.wiki_user_val = api_user
                st.session_state.wiki_pw_val = api_key
            
            st.session_state.processing = True

            with st.spinner("Wikipedia-Import im Gange..."):
                try:
                    articles_from_json = None
                    if debug_file is not None:
                        import json
                        articles_from_json = json.load(debug_file)

                    ingest_wikipedia_category(
                        api_username=st.session_state.wiki_user_val,
                        api_password=st.session_state.wiki_pw_val,
                        wiki_category=wiki_category.strip(),
                        articles_data=articles_from_json
                    )
                    
                    st.session_state.type = "success"
                    st.session_state.message = f"Import von '{wiki_category}' erfolgreich!"
                except Exception as e:
                    st.session_state.type = "error"
                    st.session_state.message = f"Fehler: {e}"
            
            st.session_state.processing = False
            st.rerun()

# Confirmation Output after processing
match st.session_state.type:
    case "error":
        st.error(st.session_state.message)
    case "success":
        st.success(st.session_state.message)

st.divider()

with st.expander("⚠️ Gefahrenzone: Datenbank verwalten"):
    st.warning("Das Leeren der Datenbank löscht alle hochgeladenen Informationen unwiderruflich.")

    admin_input = st.text_input(
        "Admin-Bestätigungswort eingeben",
        type="password",
        help="Geben Sie das in der .env festgelegte Wort ein."
    )

    if st.button("Datenbank jetzt leeren", type="primary"):
        if not admin_input:
            st.error("Bitte geben Sie das Bestätigungswort ein.")
        else:
            success, message = clear_database(admin_input)
            if success:
                st.success(message)
                time.sleep(2)
                st.rerun()
            else:
                st.error(message)

