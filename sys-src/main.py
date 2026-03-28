import streamlit as st
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# 1. SETUP PATHS
root_dir = Path(__file__).resolve().parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from backend.llm_interface import LLMInterface
from backend.neo4j_interface import Neo4jDatabase
from backend.prompt_building import PromptBuilder
from backend.wikidata_handler import WikidataRetriever, ArticleFinder, ArticleProcessor
from backend.neo4j_retriever import Neo4jRetriever

# 2. INITIALIZATION
load_dotenv()

def ensure_vector_index(db):
    """
    Checks and creates the vector index if it doesn't exist.
    """
    query = """
    CREATE VECTOR INDEX vector_index IF NOT EXISTS
    FOR (m:Chunk) ON (m.embedding)
    OPTIONS {indexConfig: {
      `vector.dimensions`: 1024,
      `vector.similarity_function`: 'cosine'
    }}
    """
    try:
        db.run_cypher(query)
        print("Vector index verified/created successfully.")
    except Exception as e:
        print(f"Error creating vector index: {e}")

# We use @st.cache_resource so the database connection persists
# across page changes and doesn't reconnect every time.
@st.cache_resource
def get_llm():
    iface = LLMInterface(
        host=os.getenv("LLM_HOST", "localhost"),
        port=os.getenv("LLM_PORT", "8000"),
        embedding_port=os.getenv("LLM_EMBED_PORT", "8000"),
        embedding_host=os.getenv("EMBEDDING_HOST", "localhost")
    )
    # Check if up, then fetch models
    iface.fetch_model()
    return iface


@st.cache_resource
def get_db():
    database = Neo4jDatabase(
        uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        username=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "password")
    )
    database.connect()

    ensure_vector_index(database)

    return database


# 3. RAG LOGIC FUNCTIONS
def get_rag_response(user_query: str, chat_history: list = None):
    prompt_builder = PromptBuilder()
    llm = get_llm()

    # Check intent of user query
    intent_prompt = prompt_builder.get_intent_prompt(user_query)
    intent = llm.chat(intent_prompt, use_history=False, maximum_tokens=100)['choices'][0]['message']['content'].strip().upper()

    graph_used = False
    retrieved_context = {}
    see_also = []
    if "WISSEN" in intent:
        db = get_db()
        vector = llm.embed_text(user_query)
        if vector:
            retriever = Neo4jRetriever(db.driver)
            retrieved_context, see_also = retriever.retrieve_enriched_context(vector)
            graph_used = True

    full_rag_prompt = prompt_builder.build_prompt(
        graph_used=graph_used,
        retrieved_context=retrieved_context,
        see_also_list=see_also,
        user_query=user_query
    )

    response_dict = llm.chat(
        message=full_rag_prompt,
        history_override=chat_history,
        temperature=0.2,
        maximum_tokens=1000
    )

    if response_dict:
        return response_dict['choices'][0]['message']['content']
    return "Fehler: Keine Antwort vom vLLM erhalten."


def split_text(text: str, chunk_size: int = 1200, overlap: int = 200):
    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        # add overlap
        start += (chunk_size - overlap)

    return chunks

def ingest_text(text: str, source: str):
    llm = get_llm()
    db = get_db()

    chunks = split_text(text)

    # Wir speichern die ID des vorherigen Knotens, um die Kette zu bilden
    prev_node_id = None

    for i, chunk_content in enumerate(chunks):
        vector = llm.embed_text(chunk_content)
        if vector:
            # Cypher Query: Erstellt den Chunk und falls ein prev_node_id existiert, die Beziehung
            query = """
            CREATE (c:Chunk {
                contents: $text, 
                source: $source, 
                embedding: $vector, 
                index: $index,
                timestamp: datetime()
            })
            RETURN elementId(c) as node_id
            """

            try:
                # 1. Node erstellen
                result = db.run_cypher(query, {
                    "text": chunk_content,
                    "source": source,
                    "vector": vector,
                    "index": i
                })
                current_node_id = result[0]['node_id']

                # 2. Wenn es nicht der erste Node ist, Kette bilden
                if prev_node_id is not None:
                    chain_query = """
                    MATCH (prev) WHERE elementId(prev) = $prev_id
                    MATCH (curr) WHERE elementId(curr) = $curr_id
                    CREATE (prev)-[:NEXT]->(curr)
                    """
                    db.run_cypher(chain_query, {
                        "prev_id": prev_node_id,
                        "curr_id": current_node_id
                    })

                # Aktuellen Knoten für den nächsten Durchlauf merken
                prev_node_id = current_node_id

            except Exception as e:
                print(f"Fehler bei Chunk {i}: {e}")

    return True

def ingest_wikipedia_category(
        api_username: str,
        api_password: str,
        wiki_category: str, 
        articles_data: list[dict]=None):
    load_dotenv()
    db = get_db()
    llm = get_llm()

    wikidata_retriever = WikidataRetriever(category_name=wiki_category)
    wikidata_relations = wikidata_retriever.get_wikidata()
    new_entities_to_reference, entities_to_download = wikidata_retriever.get_all_entities()
    # load existing entities from the graph database to prevent missing links from existing articles
    # just because they are not in the new category
    existing_graph_entities = db.get_all_article_titles()
    # Processor will look for all entities (new + existing) to create links
    combined_entities = new_entities_to_reference.union(existing_graph_entities)
    if articles_data:
        print(f"Nutze bereitgestellte Artikel-Daten ({len(articles_data)} Artikel).")
        articles = articles_data
    else:
        print(f"Lade Artikel für Kategorie '{wiki_category}' von Wikipedia herunter...")
        article_finder = ArticleFinder(username=api_username, password=api_password)
        articles = article_finder.find_articles(article_names=entities_to_download)
    article_processor = ArticleProcessor(
        llm_interface=llm, 
        articles=articles, 
        all_entities=combined_entities, 
        wikidata_relations=wikidata_relations
        )
    structured_paragraphs, all_generated_ids = article_processor.reduce_sections_to_leafs()
    existing_ids = db.filter_existing_chunks(all_generated_ids)
    if llm:
        article_processor.enrich_chunks_with_embeddings(structured_paragraphs, existing_ids)
    processed_titles = {p.article_title for p in structured_paragraphs}
    for title in processed_titles:
         if title in existing_graph_entities:
             db.clear_article_structure(title)
    db.ingest_structured_paragraphs(structured_paragraphs)
    return True

def clear_database(password_attempt: str):
    """
    Prüft das Passwort und löscht bei Erfolg alle Chunk-Knoten.
    """
    admin_password = os.getenv("ADMIN_DELETE_PASSWORD")

    if not admin_password:
        return False, "Fehler: Kein Admin-Passwort in der .env konfiguriert."

    if password_attempt == admin_password:
        try:
            db = get_db()
            # Löscht alle Knoten mit dem Label :Chunk und deren Beziehungen
            query = "MATCH (n:Chunk) DETACH DELETE n"
            db.run_cypher(query)
            return True, "Datenbank wurde erfolgreich geleert."
        except Exception as e:
            return False, f"Datenbankfehler: {e}"
    else:
        return False, "Falsches Bestätigungswort. Zugriff verweigert."

def run_custom_cypher(query: str):
    return get_db().run_cypher(query)


# 4. STREAMLIT NAVIGATION
if __name__ == "__main__":
    chat = st.Page("frontend/chat_page.py", title="Chat", icon=":material/chat_bubble:")
    upload = st.Page("frontend/upload_page.py", title="Datenbank", icon=":material/database:")
    settings = st.Page("frontend/settings_page.py", title="Einstellungen", icon=":material/settings:")

    pg = st.navigation([chat, upload, settings])
    pg.run()
