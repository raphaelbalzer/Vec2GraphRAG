# Neo4j + LLM RAG System: Docker Setup & Getting Started Guide

> *A complete guide to deploying a RAG system using Neo4j for knowledge storage and vLLM/Ollama for LLM/Embedding inference. Built with Python, Docker, and Cypher.*

**Note**: This guide was refactored by Gemini 3 Pro

**Sources**:
- [Neo4j Docker - Persisting Data](https://neo4j.com/docs/operations-manual/current/docker/introduction/#docker-simple-volumes)
- [Neo4j Python Driver - Querying](https://neo4j.com/docs/python-manual/current/query-simple/)
- [Ollama - Local LLMs](https://ollama.com/)
- [vLLM - High-Throughput Inference](https://docs.vllm.ai/en/stable/deployment/docker/)
- [Hugging Face - Text Embeddings Inference](https://github.com/huggingface/text-embeddings-inference)

---

## Table of Contents

1. [Overview & Architecture](#overview--architecture)
2. [Prerequisites](#prerequisites)
3. [Neo4j Docker Setup](#neo4j-docker-setup)
4. [Vector Index Initialization (RAG)](#vector-index-initialization-rag)
5. [Python Interface: neo4j_interface.py](#python-interface-neo4j_interfacepy)
6. [Basic Operations with Neo4j](#basic-operations-with-neo4j)
7. [Advanced Usage & Best Practices](#advanced-usage--best-practices)
8. [Troubleshooting Neo4j](#troubleshooting-neo4j)
9. [LLM & Embedding Inference Backends](#llm--embedding-inference-backends)
   - [9.1 Ollama (Low-Resource)](#ollama-low-resource)
   - [9.2 vLLM (GPU-Optimized)](#vllm-gpu-optimized)
10. [Complete RAG Workflow Example](#complete-rag-workflow-example)
11. [Additional Resources](#additional-resources)

---

## 1. Overview & Architecture <a name="overview--architecture"></a>

This backend-system combines three core components:

| Component | Role |
|---------|------|
| **Neo4j (Docker)** | Stores structured knowledge (nodes, relationships, embeddings) |
| **LLM (Ollama/vLLM)** | Generates natural language responses |
| **Embedding Model (vLLM)** | Converts text → numerical vectors for semantic search |

**Workflow**:
1. User query → embedded into vector space
2. Vector search in Neo4j → retrieves n relevant `Chunk` nodes
3. Retrieved chunks + query → sent to LLM → generates answer

>  **Pro Tip**: Use `vLLM` for production; `Ollama` for development or low-resource environments.

---

## 2. Prerequisites <a name="prerequisites"></a>

### Docker
Ensure Docker is installed and running:

```bash
docker --version
```

### Python 3.9+
```bash
python --version
```

### Python Dependencies
Install required packages:

```bash
pip install neo4j openai  # or huggingface-hub if using HF embeddings
```

>  You’ll also need the `neo4j_interface.py` wrapper (see Section 5).

---

## 3. Neo4j Docker Setup <a name="neo4j-docker-setup"></a>

### For Development (No Persistence)

```bash
docker run --restart always \
    --publish=7474:7474 --publish=7687:7687 \
    --env 'NEO4J_AUTH=neo4j/BDT!Neo4jPassword123' \
    neo4j:2025.10.1-bullseye
```

### For Production (With Persistent Data)

```bash
docker run --restart always \
    --publish=7474:7474 --publish=7687:7687 \
    --env 'NEO4J_AUTH=neo4j/BDT!Neo4jPassword123' \
    --volume=/path/to/your/data:/data \
    neo4j:2025.10.1-bullseye
```

> **Default credentials (change in production!):**  
> - Username: `neo4j`  
> - Password: `BDT!Neo4jPassword123`

**Security Note**: Never expose Neo4j to the public internet. Use reverse proxy + auth if needed.

### Access Neo4j Browser
Open in browser:  
[http://localhost:7474](http://localhost:7474)

---

## 4. Vector Index Initialization (RAG) <a name="vector-index-initialization-rag"></a>

Before semantic search works, you must create a **vector index** on the `Chunk` label.

### One-Time Setup (Run in Neo4j Browser)

```cypher
CREATE VECTOR INDEX vector_index IF NOT EXISTS
FOR (m:Chunk) ON (m.embedding)
OPTIONS {indexConfig: {
  `vector.dimensions`: 1024,
  `vector.similarity_function`: 'cosine'
}}
```

 **Why?**  
This tells Neo4j to treat `m.embedding` (a list of 1024 floats) as a vector for approximate nearest neighbor (ANN) search.

> Verify index creation:
> ```cypher
> SHOW VECTOR INDEXES
> ```

---

## 5. Python Interface: neo4j_interface.py <a name="python-interface-neo4j_interfacepy"></a>

Copy `neo4j_interface.py` into your project directory.

### Import and Initialize

```python
from neo4j_interface import Neo4jDatabase

# Initialize database connection
db = Neo4jDatabase(
    uri="neo4j://localhost:7687",
    username="neo4j",
    password="SuperPassword",
    database="neo4j"
)

# Connect to the database
db.connect()

# Your code here...

# Always close the connection when done
db.close()
```

###  Recommended: Use Context Manager

```python
from neo4j_interface import Neo4jDatabase

db = Neo4jDatabase(
    uri="neo4j://localhost:7687",
    username="neo4j",
    password="SuperPassword",
    database="neo4j"
)

with db.session():
    # Your database operations here
    # Connection is automatically managed
    pass
```

**Always use context manager** (`with db.session()`) to ensure connections are properly closed.

---

## 6. Basic Operations with Neo4j <a name="basic-operations-with-neo4j"></a>

### Create Nodes

```python
# Create a single node
db.create_node("Person", {
    "name": "Alice",
    "age": 30,
    "email": "alice@example.com"
})

# Create multiple nodes
people = [
    {"name": "Bob", "age": 25},
    {"name": "Charlie", "age": 35},
    {"name": "Diana", "age": 28}
]

for person in people:
    db.create_node("Person", person)
```

### Find Nodes

```python
# Find all nodes with a specific label
all_people = db.find_nodes("Person")
print(f"Found {len(all_people)} people")

# Find nodes with specific properties
alice = db.find_nodes("Person", properties={"name": "Alice"})
print(alice)

# Find with a limit
first_10_people = db.find_nodes("Person", limit=10)

# Find by age range using custom query
young_people = db.run_cypher("""
    MATCH (p:Person)
    WHERE p.age < 30
    RETURN p.name as name, p.age as age
""")
```

### Create Relationships

```python
# Create a relationship between two nodes
db.create_relationship(
    from_label="Person",
    from_props={"name": "Alice"},
    to_label="Person",
    to_props={"name": "Bob"},
    rel_type="KNOWS"
)

# Create relationship with properties
db.create_relationship(
    from_label="Person",
    from_props={"name": "Alice"},
    to_label="Person",
    to_props={"name": "Charlie"},
    rel_type="KNOWS",
    rel_props={"since": 2020, "strength": "strong"}
)
```

### Update Nodes

```python
# Update node properties
db.update_node(
    label="Person",
    match_props={"name": "Alice"},
    update_props={"age": 31, "city": "New York"}
)
```

### Delete Nodes

```python
# Delete a node and all its relationships
db.delete_node("Person", {"name": "Bob"}, detach=True)

# Delete a node only (fails if it has relationships)
db.delete_node("Person", {"name": "Charlie"}, detach=False)
```

### Merge Nodes (Idempotent)

```python
# Create node if it doesn't exist, or match if it does
db.merge_node("Person", {"name": "Eve", "age": 27})

# If you run this again, it won't create a duplicate
db.merge_node("Person", {"name": "Eve", "age": 27})
```

---

## 7. Advanced Usage & Best Practices <a name="advanced-usage--best-practices"></a>

### Custom Cypher Queries (with Parameters!)

```python
# Run any custom Cypher query
results = db.run_cypher("""
    MATCH (p:Person)-[:KNOWS]->(friend:Person)
    WHERE p.age > 25
    RETURN p.name as person, 
           friend.name as friend, 
           p.age as age
    ORDER BY p.age DESC
""")

for record in results:
    print(f"{record['person']} (age {record['age']}) knows {record['friend']}")
```
```python
# Safer and more efficient than string concatenation
results = db.run_cypher("""
    MATCH (p:Person)
    WHERE p.age > $min_age AND p.age < $max_age
    RETURN p
""", parameters={
    "min_age": 25,
    "max_age": 40
})
```

**Always use parameters** — prevents injection and improves performance.

### Statistics

```python
# Count all nodes
total_nodes = db.get_node_count()
print(f"Total nodes: {total_nodes}")

# Count nodes by label
person_count = db.get_node_count("Person")
print(f"Total people: {person_count}")

# Count all relationships
total_rels = db.get_relationship_count()
print(f"Total relationships: {total_rels}")

# Count relationships by type
knows_count = db.get_relationship_count("KNOWS")
print(f"KNOWS relationships: {knows_count}")
```

### Batch Operations

For large datasets, process in chunks:

```python
batch_size = 50
for i in range(0, len(data), batch_size):
    batch = data[i:i + batch_size]
    for item in batch:
        db.merge_node("Person", item)
```

### Error Handling

```python
from neo4j.exceptions import Neo4jError

try:
    db.create_node("Person", {"name": "Test"})
except Neo4jError as e:
    print(f"Database error: {e.message}")
    print(f"Error code: {e.code}")
```

### Connection Management

```python
# ✓ GOOD: Use try-finally or context manager
try:
    db.connect()
    # your operations
finally:
    db.close()

# ✓ BETTER: Use context manager
with db.session():
    # your operations
```

### Complete Example
Here's a complete example that demonstrates the workflow:
```python
from neo4j_interface import Neo4jDatabase

# Initialize database
db = Neo4jDatabase(
    uri="neo4j://localhost:7687",
    username="neo4j",
    password="SuperPassword",
    database="neo4j"
)

try:
    # Connect
    db.connect()
    print("✓ Connected to Neo4j")
    
    # Create nodes
    print("\n→ Creating nodes...")
    db.create_node("Person", {"name": "Alice", "age": 42, "role": "Developer"})
    db.create_node("Person", {"name": "Bob", "age": 19, "role": "Intern"})
    db.create_node("Person", {"name": "Carol", "age": 35, "role": "Manager"})
    print("✓ Nodes created")
    
    # Create relationships
    print("\n→ Creating relationships...")
    db.create_relationship(
        from_label="Person",
        from_props={"name": "Alice"},
        to_label="Person",
        to_props={"name": "Bob"},
        rel_type="MENTORS"
    )
    db.create_relationship(
        from_label="Person",
        from_props={"name": "Carol"},
        to_label="Person",
        to_props={"name": "Alice"},
        rel_type="MANAGES"
    )
    print("✓ Relationships created")
    
    # Query data
    print("\n→ Querying team structure...")
    results = db.run_cypher("""
        MATCH (manager:Person)-[:MANAGES]->(dev:Person)-[:MENTORS]->(intern:Person)
        RETURN manager.name as manager,
               dev.name as developer,
               intern.name as intern
    """)
    
    for record in results:
        print(f"  {record['manager']} manages {record['developer']} who mentors {record['intern']}")
    
    # Statistics
    print(f"\n→ Database Statistics:")
    print(f"  Total people: {db.get_node_count('Person')}")
    print(f"  Total relationships: {db.get_relationship_count()}")
    
    # Find specific people
    print("\n→ Finding developers...")
    developers = db.find_nodes("Person", properties={"role": "Developer"})
    for dev in developers:
        print(f"  {dev['name']} - {dev['role']}")
    
    # Update data
    print("\n→ Updating Bob's role...")
    db.update_node(
        label="Person",
        match_props={"name": "Bob"},
        update_props={"role": "Junior Developer"}
    )
    print("✓ Bob promoted!")
    
    print("\n✓ All operations completed successfully!")

except Exception as e:
    print(f"✗ Error: {e}")

finally:
    # Always close the connection
    db.close()
    print("\n✓ Connection closed")
```
---

## 8. Troubleshooting Neo4j <a name="troubleshooting-neo4j"></a>

### Connection Issues

**Problem**: Cannot connect to Neo4j
```
Neo4j error: Neo.ClientError.Security.Unauthorized
```

**Solution**:
- Check that Docker container is running: `docker ps`
- Verify credentials match what's in the docker run command
- Check port 7687 is not blocked by firewall

### Authentication Failed

**Problem**: Wrong username/password
```
Neo4j error: Neo.ClientError.Security.Unauthorized
```

**Solution**:
```python
# Make sure credentials match your Docker setup
db = Neo4jDatabase(
    uri="neo4j://localhost:7687",
    username="neo4j",
    password="SuperPassword",  # Check this!
    database="neo4j"
)
```

### Database Not Found

**Problem**: Database doesn't exist
```
Neo4j error: Neo.ClientError.Database.DatabaseNotFound
```

**Solution**:
```python
# Use default "neo4j" database
db = Neo4jDatabase(
    uri="neo4j://localhost:7687",
    username="neo4j",
    password="SuperPassword",
    database="neo4j"  # Default database
)
```

### Query Syntax Errors

**Problem**: Invalid Cypher query
```
Neo4j error: Neo.ClientError.Statement.SyntaxError
```

**Solution**:
- Check Cypher syntax in Neo4j Browser (http://localhost:7474)
- Validate query structure
- Check for typos in labels and properties

---

## 9. LLM & Embedding Inference Backends <a name="llm--embedding-inference-backends"></a>

Choose based on your hardware:

| Backend | Best For | GPU Required | Concurrent Users |
|---------|----------|--------------|------------------|
| **Ollama** | Laptops, low-RAM, dev |  No | Low |
| **vLLM** | Servers, production, high throughput | Yes | High |

---

## 9.1 Ollama (Low-Resource)

#### 1. Installation (Linux) 
This installs Ollama and automatically starts the background service.

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

#### 2. Download the model

```bash
ollama pull hf.co/unsloth/gemma-3n-E4B-it-GGUF
```

#### 3. Run/Test the model (CLI)

```bash
ollama run hf.co/unsloth/gemma-3n-E4B-it-GGUF
```

#### API Endpoint

- **API Endpoint**: `http://localhost:11434/v1`
- **Test connection**:

```bash
curl http://localhost:11434/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ollama" \
  -d '{
    "model": "hf.co/unsloth/gemma-3n-E4B-it-GGUF",
    "messages": [{"role": "user", "content": "Hallo!"}]
  }'
```

### License & Attribution
This project uses **Gemma**, a large language model provided by Google.

*   **Notice:** Gemma is provided under and subject to the Gemma Terms of Use found at [ai.google.dev/gemma/terms](https://ai.google.dev/gemma/terms).
*   **Model Source:** This setup uses a quantized/modified version (`unsloth/gemma-3n...`) to run efficiently on local hardware.
---

### 9.2 vLLM (GPU-Optimized) <a name="vllm-gpu-optimized"></a>

Run **two separate containers**: one for chat, one for embeddings.

This setup consists of two separate services:
1.  **Chat Generation:** Runs the Llama-3 German model on port `8000`. 
2.  **Embeddings:** Runs a multilingual embedding model on port `8001`.

---

### 9.2.1  Service 1: Chat Server
*   **Source:** [vLLM Documentation](https://docs.vllm.ai/en/stable/deployment/docker/)
*   **Port:** 8000
*   **Model:** `mayflowergmbh/Wiedervereinigung-7b-dpo-laser`

**Run Command:**
```bash
docker run --runtime nvidia --gpus all \
    -v ~/.cache/huggingface:/root/.cache/huggingface \
    -p 8000:8000 \
    --ipc=host \
    vllm/vllm-openai:latest \
    --model mayflowergmbh/Wiedervereinigung-7b-dpo-laser \
    --gpu-memory-utilization 0.7 \
    --max-model-len=2000 # Optional
```
One-liner:
```bash
docker run --runtime nvidia --gpus all -v ~/.cache/huggingface:/root/.cache/huggingface -p 8000:8000 --ipc=host vllm/vllm-openai:latest --model mayflowergmbh/Wiedervereinigung-7b-dpo-laser --gpu-memory-utilization 0.7 --max-model-len=2000
```

---

### 9.2.2 Service 2: Embedding Server 
*   **Source:** [HuggingFace Text Embeddings Inference](https://github.com/huggingface/text-embeddings-inference)
*   **Port:** 8001
*   **Model:** `intfloat/multilingual-e5-large` (Optimized for German/English)

Since Llama-3 is a generation-only model, we run a dedicated lightweight server for vector embeddings.

**Run Command:**
```bash
docker run --runtime nvidia --gpus all \
    -v ~/.cache/huggingface:/root/.cache/huggingface \
    -p 8001:8000 \
    --ipc=host \
    vllm/vllm-openai:latest \
    --model intfloat/multilingual-e5-large \
    --task embed \
    --gpu-memory-utilization 0.2
```

One-liner:
```bash
docker run --runtime nvidia --gpus all -v ~/.cache/huggingface:/root/.cache/huggingface -p 8001:8000 --ipc=host vllm/vllm-openai:latest --model intfloat/multilingual-e5-large --task embed --gpu-memory-utilization 0.2
```

---

## 10. Complete RAG Workflow Example <a name="complete-rag-workflow-example"></a>

```python
from neo4j_interface import Neo4jDatabase

# Step 1: Connect to Neo4j
db = Neo4jDatabase(
    uri="neo4j://localhost:7687",
    username="neo4j",
    password="BDT!Neo4jPassword123",
    database="neo4j"
)

try:
    with db.session():
        # Create sample data
        db.create_node("Chunk", {
            "text": "Die Hauptstadt von Deutschland ist Berlin.",
            "embedding": [0.1, 0.2, ..., 0.9]  # ← from embedding model
        })

        # Query via vector similarity (pseudo-code — implement in your embedding client)
        query_embedding = [0.11, 0.22, ..., 0.91]  # ← from vLLM/Ollama embedding API
        results = db.run_cypher("""
            CALL db.index.vector.queryNodes('vector_index', 5, $query_embedding)
            YIELD node, score
            RETURN node.text AS text, score
            ORDER BY score DESC
        """, parameters={"query_embedding": query_embedding})

        for record in results:
            print(f"Relevant text: {record['text']} (score: {record['score']:.3f})")

except Exception as e:
    print(f"Error: {e}")
finally:
    db.close()
```

>  In practice, you’d call your **vLLM/Ollama embedding API** to generate `query_embedding` from user input.

---

## 11. Additional Resources <a name="additional-resources"></a>

| Tool | Link |
|------|------|
| Neo4j Browser (UI) | http://localhost:7474 |
| Neo4j Documentation | https://neo4j.com/docs/ |
| Cypher Manual | https://neo4j.com/docs/cypher-manual/current/ |
| Ollama | https://ollama.com/ |
| vLLM | https://docs.vllm.ai/ |
| Hugging Face Embeddings | https://huggingface.co/intfloat/multilingual-e5-large |
| Gemma Terms of Use | https://ai.google.dev/gemma/terms |

[Back to Top](#table-of-contents)

