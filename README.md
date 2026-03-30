# Vec2GraphRAG — Vector-Supported to Graph-Augmented RAG

> **A hybrid Retrieval-Augmented Generation system that combines semantic vector search with graph-based context expansion to produce more precise, structured, and explainable answers — deployable on modest hardware without large cloud LLMs.**

[![License: MIT](https://img.shields.io/badge/Source%20Code-MIT-blue.svg)](LICENSE)
[![Docs: CC BY 4.0](https://img.shields.io/badge/Docs-CC%20BY%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-green.svg)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-blue.svg)](https://docs.docker.com/compose/)
[![Neo4j](https://img.shields.io/badge/Neo4j-2025.10-008cc1.svg)](https://neo4j.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.52-FF4B4B.svg)](https://streamlit.io/)

**Technical Report:** [CL-TR-2026-42](sys-doc/2026_Balzer_etal_Vec2GraphRAG_Technical_Report.pdf) · **Presentation:** [Vec2GraphRAG Slides](sys-doc/Vec2GraphRAG_Presentation.pdf)  
**Authors:** Raphael Balzer, Christian Rute, Hannes Süß, Kevin Paulus · OTH Amberg-Weiden, March 2026

---

## Table of Contents

1. [Overview](#overview)
2. [Key Features](#key-features)
3. [Architecture](#architecture)
4. [Knowledge Graph & ETL Pipeline](#knowledge-graph--etl-pipeline)
5. [Retrieval & Prompt Building Pipeline](#retrieval--prompt-building-pipeline)
6. [Quickstart Guide](#quickstart-guide)
7. [Project Structure](#project-structure)
8. [Configuration](#configuration)
9. [License](#license)

---

## Overview

Traditional RAG systems retrieve knowledge by flat vector similarity search, treating the knowledge base as an unordered collection of text chunks. This approach struggles with complex queries that require understanding of *relationships* between entities, hierarchical document structure, or multi-hop reasoning.

**Vec2GraphRAG** addresses these limitations by:

1. **Building a structured knowledge graph** from Wikipedia articles and Wikidata relations using an automated ETL pipeline.
2. **Combining vector search with graph traversal** at query time to expand context with related, semantically typed information.
3. **Assembling modular, structured prompts** that ground the LLM's response in identifiable sources and hierarchical context — enabling verifiable, explainable answers.

The result is a practical system that allows smaller, resource-efficient LLMs to answer complex, domain-specific questions more accurately than with plain vector retrieval alone.

---

## Key Features

| Feature | Description |
|---|---|
| 🔀 **Hybrid Retrieval** | Vector similarity search + graph traversal for richer context |
| 🧠 **Intent Classification** | Lightweight LLM classifier routes queries: `SMALLTALK` (no retrieval) vs. `WISSEN` (full pipeline) |
| 🗺️ **Structured Knowledge Graph** | Neo4j graph with hierarchical article structure and Wikidata-enriched semantic relations |
| 🔗 **Multi-hop Reasoning** | Graph traversal discovers related articles and injects their abstracts as background knowledge |
| 📥 **Automated ETL Pipeline** | Wikipedia categories + Wikidata SPARQL → structured Neo4j graph, fully automated |
| 🖥️ **Streamlit Frontend** | Chat interface, database management, and customizable settings in one web app |
| 🐳 **Containerized Microservices** | All services orchestrated via Docker Compose — fully reproducible and isolated |
| 💡 **Runs on Modest Hardware** | Hybrid GPU/CPU offloading via llama.cpp enables operation even with limited VRAM |

---

## Architecture

Vec2GraphRAG follows a **containerized microservices architecture** orchestrated with Docker Compose. The Streamlit application acts as the central client, coordinating all backend services.

```
┌──────────────────────────────────────────────────────────┐
│                  Streamlit Application                   │
│            (Chat · Database · Settings)                  │
└───────┬────────────────┬─────────────────┬──────────────┘
        │ Bolt :7687     │ HTTP :8000      │ HTTP :11434
        ▼                ▼                 ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐
│  Neo4j Graph │  │ vLLM Service │  │Ollama Service│  │  Model Initializer │
│   Database   │  │ (Embeddings) │  │  (LLM Gen.)  │  │  (GGUF Puller)     │
│  v2025.10    │  │ e5-large     │  │  Gemma 3n    │  │  (startup trigger) │
└──────────────┘  └──────────────┘  └──────────────┘  └────────────────────┘
```

### Service Summary

| Service | Technology | Role |
|---|---|---|
| **Graph Database** | Neo4j 2025.10 | Stores the knowledge graph (articles, sections, chunks, embeddings, relations) |
| **Embedding Service** | vLLM + `intfloat/multilingual-e5-large` | Generates 1024-dimensional multilingual text embeddings |
| **LLM Generation** | Ollama + `unsloth/gemma-3n-E4B-it-GGUF` | Generates natural language responses; supports hybrid GPU/CPU offloading |
| **Frontend & Orchestration** | Streamlit (Python 3.12) | User interface and RAG pipeline orchestration |
| **Model Initializer** | curl container | Automatically pulls the GGUF model on startup |

All services communicate over a dedicated Docker bridge network (`bdt_net`). Only the Streamlit app (`:8501`) and Neo4j browser (`:7474`) are exposed to the host.

---

## Knowledge Graph & ETL Pipeline

The knowledge graph is built through a **fully automated ETL pipeline** that fuses unstructured Wikipedia text with structured semantic relations from Wikidata. Instead of ingesting the entire Wikipedia corpus, the system follows a *scoped domain strategy*: graph construction is limited to selected Wikipedia categories, maintaining thematic density while enabling incremental expansion.

### Graph Data Model

```
Article ──HAS_SECTION──► SectionNode ──HAS_SUBSECTION──► SectionNode
                                                              │
                                               HAS_PARAGRAPH  │
                                                              ▼
                                                      ParagraphNode
                                                              │
                                                    HAS_CHUNK  │
                                                              ▼
                                          Chunk ──NEXT──► Chunk ──NEXT──► ...
                                            │
                                   REFERENCES / <WikidataRelation>
                                            │
                                            ▼
                                         Article
```

| Node / Relation | Description |
|---|---|
| `Article` | Root node with title and Wikipedia URL |
| `SectionNode` | Represents the article hierarchy via `HAS_SUBSECTION` chains |
| `ParagraphNode` | Container grouping the text chunks of a paragraph |
| `Chunk` | Smallest text unit — stores clean text, sequence index, and embedding vector |
| `NEXT` | Links sequential chunks to preserve narrative flow |
| `REFERENCES` / Wikidata relation | Typed edges from chunks to referenced articles (e.g., `is_part_of`, `MENTIONS`) |

### ETL Pipeline Stages

1. **Data Acquisition** (`WikidataRetriever`, `ArticleFinder`):
   - Resolves all articles in a Wikipedia category via the MediaWiki API.
   - Queries the Wikidata SPARQL endpoint for semantic relations between category articles.
   - Downloads full article texts in Wikitext format via the Wikimedia Enterprise API (parallel downloads).

2. **Text Processing & Chunking** (`ArticleProcessor`):
   - Parses Wikitext into a hierarchical section/paragraph structure.
   - Strips non-content sections (References, External Links) and markup, preserving internal wikilinks.
   - Splits paragraphs into overlapping chunks using LangChain's `RecursiveCharacterTextSplitter` (respects the embedding model's token limits).
   - Assigns deterministic MD5-based chunk IDs for idempotent re-ingestion.
   - Enriches each chunk with typed cross-references: Wikidata semantic relations take precedence; otherwise a generic `MENTIONS` relation is used.

3. **Graph Construction & Ingestion** (`Neo4jDatabase`):
   - Reconstructs the document hierarchy in Neo4j using `MERGE` / `UNWIND` Cypher transactions.
   - Computes and stores embeddings only for newly encountered chunks (incremental updates).
   - Links sequential chunks via `NEXT` relationships.
   - Creates typed `REFERENCES` edges from chunks to referenced article nodes.

---

## Retrieval & Prompt Building Pipeline

At query time, the system runs a **multi-stage hybrid retrieval process**:

### 1. Intent Classification
A lightweight LLM call classifies the user query as either:
- **`SMALLTALK`** → bypasses retrieval; responds with a concise conversational reply.
- **`WISSEN`** → triggers the full embedding + graph retrieval pipeline.

### 2. Vector Search & Thresholding
The query is embedded and a vector similarity search is performed on the `chunk_embeddings_idx` index (depth 12 candidates). Only chunks exceeding a strict similarity threshold are considered, ensuring high precision.

### 3. Graph Traversal & Context Enrichment
For each validated chunk:
- A bottom-up traversal reconstructs the **hierarchical metadata path** (Article → Section).
- The sequential `NEXT` relationship optionally appends the **succeeding chunk** to preserve textual flow.
- All outgoing `REFERENCES` edges are collected and counted across all results.

### 4. Top Reference Injection
The most frequently referenced article is identified. Its **abstract chunk** is prepended to the context as background knowledge, providing the LLM with a global conceptual frame.

### 5. Structured Prompt Assembly
The `PromptBuilder` assembles a modular German prompt containing:
- A system prompt defining the LLM's role and constraints (no hallucination, cite sources).
- Up to six context blocks, each with source URL, hierarchy path, and chunk text.
- A *Verwandte Themen* (Related Topics) section with the most-referenced articles.
- The original user question.

---

## Quickstart Guide

### Prerequisites
- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/) installed
- NVIDIA GPU with drivers installed (recommended; CPU-only mode is slower but supported)

### Steps

1. Navigate into the `sys-src` folder:
   ```bash
   cd sys-src
   ```

2. Copy the environment template and adjust values if needed:
   ```bash
   cp template.env .env
   ```

3. Start all services:
   ```bash
   docker compose up --build -d
   ```

4. Wait until the LLM model is fully downloaded (this may take several minutes on first run):
   ```bash
   docker logs -f bdt_model_loader
   ```

5. Open the Streamlit web interface in your browser:
   ```
   http://127.0.0.1:8501/
   ```

> **Note:** The first response after startup will take longer, as the model needs to be loaded into GPU/RAM.

---

## Project Structure

```
Vec2GraphRAG/
├── sys-doc/
│   ├── 2026_Balzer_etal_Vec2GraphRAG_Technical_Report.pdf
│   └── Vec2GraphRAG_Presentation.pdf
└── sys-src/
    ├── main.py                  # Streamlit entry point & RAG orchestration
    ├── docker-compose.yml       # Multi-service container orchestration
    ├── Dockerfile               # Streamlit app container definition
    ├── requirements.txt         # Python dependencies
    ├── template.env             # Environment variable template
    ├── frontend/
    │   ├── chat_page.py         # Chat UI with streaming and history
    │   ├── upload_page.py       # Data ingestion (text, files, Wikipedia)
    │   └── settings_page.py     # UI customization (theme, font, background)
    └── backend/
        ├── neo4j_interface.py   # Neo4j driver wrapper (CRUD + Cypher)
        ├── neo4j_retriever.py   # Hybrid vector+graph retrieval logic
        ├── llm_interface.py     # OpenAI-compatible LLM & embedding client
        ├── prompt_building.py   # Modular prompt assembly
        └── wikidata_handler/
            ├── wikidata_retriever.py   # Wikidata SPARQL queries
            ├── article_finder.py       # Wikimedia Enterprise API downloader
            └── article_processor.py   # Wikitext parsing, chunking, enrichment
```

---

## Configuration

Copy `sys-src/template.env` to `sys-src/.env` and adjust the values:

```env
# LLM Generation Service (Ollama)
LLM_HOST=ollama_service        # Docker service name (or localhost for local Ollama)
LLM_PORT=11434

# Embedding Service (vLLM)
EMBEDDING_HOST=vllm_service    # Docker service name (or localhost)
LLM_EMBED_PORT=8000

# Neo4j Graph Database
NEO4J_URI=bolt://neo4j_db:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_secure_password

# Admin password to clear the database via the UI
ADMIN_DELETE_PASSWORD=your_admin_password
```

The Neo4j browser UI is accessible at `http://localhost:7474` after startup.

---

## License

The **source code** of this project is licensed under the [MIT License](LICENSE).  
The **technical report and documentation** are licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

> **Gemma notice:** This project uses the Gemma model family provided by Google. Use is subject to the [Gemma Terms of Use](https://ai.google.dev/gemma/terms).

### Citation

If you use Vec2GraphRAG in your research, please cite the technical report:

```bibtex
@techreport{balzer2026vec2graphrag,
  title     = {Vec2GraphRAG: Vector-Supported to Graph-Augmented RAG},
  author    = {Balzer, Raphael and Rute, Christian and S{\"u}{\ss}, Hannes and Paulus, Kevin},
  year      = {2026},
  month     = {March},
  number    = {CL-TR-2026-42},
  institution = {Ostbayerische Technische Hochschule Amberg-Weiden, Department of Electrical Engineering, Media, and Computer Science},
  address   = {Amberg, Germany}
}
```

