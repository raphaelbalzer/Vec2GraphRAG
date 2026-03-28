# Source: https://neo4j.com/docs/python-manual/current/query-simple/
# File was refactored by: Gemini 3 Pro Preview
from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError
from typing import List, Dict, Any, Optional, Set, Tuple
from contextlib import contextmanager
import logging
from backend.wikidata_handler import StructuredParagraph


class Neo4jDatabase:
    """
    Extensible wrapper class for Neo4j database operations.
    Provides a framework for adding custom database functions on demand.
    """

    def __init__(self, uri: str, username: str, password: str, database: str = "neo4j"):
        """
        Initialize Neo4j database connection.

        Args:
            uri: Database URI (e.g., "neo4j://localhost", "neo4j+s://xxx.databases.neo4j.io")
            username: Database username
            password: Database password
            database: Database name (default: "neo4j")
        """
        self.uri = uri
        self.auth = (username, password)
        self.database = database
        self.driver = None
        self.logger = self._setup_logger()

    def _setup_logger(self) -> logging.Logger:
        """Setup basic logging for database operations."""
        logger = logging.getLogger(__name__)
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        return logger

    def connect(self) -> None:
        """Establish connection to the database."""
        try:
            self.driver = GraphDatabase.driver(self.uri, auth=self.auth)
            self.driver.verify_connectivity()
            self.logger.info("Successfully connected to Neo4j database")

            self.setup_rag_schema()

        except Neo4jError as e:
            self.logger.error(f"Failed to connect: {e.message}")
            raise

    def close(self) -> None:
        """Close the database connection."""
        if self.driver:
            self.driver.close()
            self.driver = None
            self.logger.info("Database connection closed")

    @contextmanager
    def session(self):
        """Context manager for automatic connection handling."""
        if not self.driver:
            self.connect()
        try:
            yield self
        finally:
            pass  # Keep connection open for reuse

    def execute_query(self, query: str, parameters: Optional[Dict[str, Any]] = None,
                      routing: str = "w") -> Tuple[List, Any, List]:
        """
        Execute a Cypher query with parameters.

        Args:
            query: Cypher query string
            parameters: Query parameters
            routing: Query routing ("w" for write, "r" for read)

        Returns:
            Tuple of (records, summary, keys)
        """
        if not self.driver:
            self.connect()

        try:
            records, summary, keys = self.driver.execute_query(
                query,
                parameters or {},
                database_=self.database,
                routing_=routing
            )
            return records, summary, keys
        except Neo4jError as e:
            self.logger.error(f"Query execution failed: {e.message}")
            self._handle_error(e)
            raise

    def _handle_error(self, error: Neo4jError) -> None:
        """Handle different types of Neo4j errors."""
        if error.find_by_gql_status('42001'):
            self.logger.error("Syntax error in query")
        elif error.find_by_gql_status('42NFF'):
            self.logger.error("Permission denied - insufficient privileges")
        else:
            self.logger.error(f"Neo4j error: {error.code}")

    # ============================================================================
    # CORE DATABASE OPERATIONS - Extend this section with new functions
    # ============================================================================

    def get_all_article_titles(self) -> Set[str]:
        """
        Retrieve all article titles from the database.
        
        Returns:
            Set of article titles
        """
        query = "MATCH (a:Article) RETURN a.title as title"
        records, _, _ = self.execute_query(query, routing="r")
        return {r["title"] for r in records}
    
    def filter_existing_chunks(self, chunk_ids: List[str]) -> Set[str]:
        """
        Given a list of chunk IDs, return the subset that already exists in the database.

        Args:
            chunk_ids: List of chunk IDs to check
        
        Returns:
            Set of existing chunk IDs
        """
        if not chunk_ids:
            return set()
        
        query = """
        MATCH (c:Chunk)
        WHERE c.id IN $ids
        RETURN c.id AS id
        """
        records, _, _ = self.execute_query(query, {"ids": chunk_ids}, routing="r")
        return {r["id"] for r in records}
        
    def clear_article_structure(self, article_title: str):
        """Deletes all SectionNode and ParagraphNode related to the given article."""
        query = """
        MATCH (a:Article {title: $title})
        OPTIONAL MATCH (a)-[:HAS_SECTION*]->(s:SectionNode)
        OPTIONAL MATCH (a)-[:HAS_SECTION|HAS_SUBSECTION*]->(s_leaf)-[:HAS_PARAGRAPH]->(p:ParagraphNode)
        DETACH DELETE s, p
        """
        self.execute_query(query, {"title": article_title})

    def setup_rag_schema(self):
        """Creates necessary constraints and indexes for the RAG graph."""
        constraints = [
            "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Article) REQUIRE a.title IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (p:ParagraphNode) REQUIRE p.id IS UNIQUE"
        ]

        self.logger.info("Setting up RAG schema constraints...")
        for q in constraints:
            try:
                self.execute_query(q)
            except Exception as e:
                self.logger.warning(f"Could not create constraint: {e}")

        self.logger.info("Ensuring vector index exists...")

        try:
            self.execute_query("DROP INDEX vector_index IF EXISTS")
            self.logger.info("Dropped conflicting index 'vector_index' if it existed.")
        except Exception as e:
            self.logger.warning(f"Error checking for old index: {e}")

        vector_index_query = """
        CREATE VECTOR INDEX chunk_embeddings_idx IF NOT EXISTS
        FOR (n:Chunk) ON (n.embedding)
        OPTIONS {indexConfig: {
          `vector.dimensions`: 1024,
          `vector.similarity_function`: 'cosine'
        }}
        """
        try:
            self.execute_query(vector_index_query)
        except Exception as e:
            self.logger.warning(f"Could not create vector index: {e}")
        self.logger.info("Schema setup complete.")

    def ingest_structured_paragraphs(self, paragraphs: List[StructuredParagraph]):
        """
        Uploads structured paragraphs using the specific RAG logic.
        Replaces the old Neo4jManager.upload_paragraphs method.

        Args:
            paragraphs: List of StructuredParagraph objects to ingest
        """
        if not paragraphs:
            self.logger.warning("No paragraphs provided for ingestion.")
            return

        # 1. Create schema
        self.setup_rag_schema()
        self.logger.info(f"Starting ingestion of {len(paragraphs)} paragraphs...")

        # 2. Upload per paragraph
        success_count = 0

        cypher_query = """
        MERGE (art:Article {title: $article_title})
        SET art.url = $article_url, art.status = 'ingested'
        WITH art
        
        // --- HIERARCHY BUILDING ---
        CALL (art) {
            WITH art WHERE size($hierarchy_path) > 0
            UNWIND range(0, size($hierarchy_path) - 1) AS i
            MERGE (sect:SectionNode {title: $hierarchy_path[i], article: $article_title})
            WITH art, collect(sect) AS sections
            WITH art, sections, sections[0] AS root, last(sections) AS leaf
            MERGE (art)-[:HAS_SECTION]->(root)
            FOREACH (idx IN range(0, size(sections)-2) |
                FOREACH (p IN [sections[idx]] | FOREACH (c IN [sections[idx+1]] | MERGE (p)-[:HAS_SUBSECTION]->(c)))
            )
            RETURN leaf AS leaf_section
            UNION
            WITH art WHERE size($hierarchy_path) = 0
            RETURN null AS leaf_section
        }
        WITH art, coalesce(leaf_section, art) AS parent_node

        MERGE (para:ParagraphNode {id: $paragraph_id})
        SET para.title = $section_title, para.level = $level
        MERGE (parent_node)-[:HAS_PARAGRAPH]->(para)

        // --- CHUNK PROCESSING ---
        WITH para
        UNWIND $chunks_data AS chunk_datum

        MERGE (chk:Chunk {id: chunk_datum.id})
        SET chk.contents = chunk_datum.text,
            chk.sequence_index = chunk_datum.sequence_index
        
        // IMPORTANT: Only set embedding if it is NOT null (Delta Logic)
        FOREACH (_ IN CASE WHEN chunk_datum.embedding IS NOT NULL THEN [1] ELSE [] END |
            SET chk.embedding = chunk_datum.embedding
        )

        MERGE (para)-[:HAS_CHUNK]->(chk)

        // --- REFERENCES (Protection against Downgrade) ---
        FOREACH (ref IN chunk_datum.references |
            MERGE (target:Article {title: ref.target_page})
            MERGE (chk)-[r:REFERENCES]->(target)
            
            // IMPORTANT: Do not overwrite 'INVENTED_BY' with 'MENTIONS'
            FOREACH (_ IN CASE 
                WHEN r.relation_type IS NULL THEN [1]
                WHEN r.relation_type = 'MENTIONS' AND ref.is_semantic_fact THEN [1] 
                WHEN r.relation_type = ref.relation_type THEN [1]
                ELSE [] END | 
                
                SET r.anchor_text = ref.anchor_text,
                    r.relation_type = ref.relation_type,
                    r.is_semantic = ref.is_semantic_fact
            )
        )

        // NEXT CHAIN
        WITH para, chk ORDER BY chk.sequence_index ASC
        WITH para, collect(chk) AS sorted_chunks
        FOREACH (i IN range(0, size(sorted_chunks)-2) |
            FOREACH (c1 IN [sorted_chunks[i]] | FOREACH (c2 IN [sorted_chunks[i+1]] | MERGE (c1)-[:NEXT]->(c2)))
        )
        """

        for p in paragraphs:
            try:
                # Payload preparation
                paragraph_id = f"para_{hash(p.article_title + p.section_title)}"
                chunks_payload = [
                    {
                        "id": c.chunk_id,
                        "text": c.text,
                        "sequence_index": c.sequence_index,
                        "references": c.references,
                        "embedding": c.embedding
                    }
                    for c in p.chunks
                ]
                
                # Parameter Dictionary
                params = {
                    "article_title": p.article_title,
                    "article_url": p.article_url,
                    "section_title": p.section_title,
                    "paragraph_id": paragraph_id,
                    "level": p.level,
                    "hierarchy_path": p.hierarchy_path,
                    "chunks_data": chunks_payload
                }

                self.execute_query(cypher_query, parameters=params)
                success_count += 1
                
            except Exception as e:
                self.logger.error(f"Failed to ingest paragraph {p.section_title} in article {p.article_title}: {e}")

        self.logger.info(f"Ingestion finished. Successfully processed {success_count}/{len(paragraphs)} paragraphs.")

    def create_node(self, label: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a single node with given label and properties.

        Args:
            label: Node label (e.g., "Person", "Product")
            properties: Dictionary of node properties

        Returns:
            Summary information about the operation
        """
        query = f"CREATE (n:{label} $properties) RETURN n"
        records, summary, keys = self.execute_query(query, {"properties": properties})

        self.logger.info(f"Created {summary.counters.nodes_created} node(s)")
        return {
            "nodes_created": summary.counters.nodes_created,
            "time_ms": summary.result_available_after
        }

    def merge_node(self, label: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create node if it doesn't exist, or match existing node.

        Args:
            label: Node label
            properties: Dictionary of node properties

        Returns:
            Summary information about the operation
        """
        selection = "{" + ", ".join([f"{k}: $properties.{k}" for k in properties]) + "}"

        query = f"MERGE (n:{label} {selection}) RETURN n"
        records, summary, keys = self.execute_query(query, {"properties": properties})

        return {
            "nodes_created": summary.counters.nodes_created,
            "time_ms": summary.result_available_after
        }

    def create_relationship(self, from_label: str, from_props: Dict[str, Any],
                            to_label: str, to_props: Dict[str, Any],
                            rel_type: str, rel_props: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Create a relationship between two nodes.

        Args:
            from_label: Label of source node
            from_props: Properties to match source node
            to_label: Label of target node
            to_props: Properties to match target node
            rel_type: Relationship type (e.g., "KNOWS", "PURCHASED")
            rel_props: Optional relationship properties

        Returns:
            Summary information about the operation
        """
        # Converts dict keys into Cypher syntax: {key: $param.key}
        from_selection = "{" + ", ".join([f"{k}: $from_props.{k}" for k in from_props]) + "}"
        to_selection = "{" + ", ".join([f"{k}: $to_props.{k}" for k in to_props]) + "}"

        rel_props_str = "" if not rel_props else " $rel_props"

        query = f"""
            MATCH (a:{from_label} {from_selection})
            MATCH (b:{to_label} {to_selection})
            CREATE (a)-[r:{rel_type}{rel_props_str}]->(b)
            RETURN r
        """

        records, summary, keys = self.execute_query(
            query,
            {
                "from_props": from_props,
                "to_props": to_props,
                "rel_props": rel_props or {}
            }
        )

        self.logger.info(f"Created {summary.counters.relationships_created} relationship(s)")
        return {
            "relationships_created": summary.counters.relationships_created,
            "time_ms": summary.result_available_after
        }

    def find_nodes(self, label: str, properties: Optional[Dict[str, Any]] = None,
                   limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Find nodes by label and optional properties.

        Args:
            label: Node label to search for
            properties: Optional properties to filter by
            limit: Maximum number of results

        Returns:
            List of matching nodes as dictionaries
        """
        where_clause = ""
        if properties:
            conditions = [f"n.{key} = ${key}" for key in properties.keys()]
            where_clause = "WHERE " + " AND ".join(conditions)

        limit_clause = f"LIMIT {limit}" if limit else ""

        query = f"""
            MATCH (n:{label})
            {where_clause}
            RETURN n
            {limit_clause}
        """

        records, summary, keys = self.execute_query(
            query,
            properties or {},
            routing="r"
        )

        results = [record["n"] for record in records]
        self.logger.info(f"Found {len(results)} node(s)")
        return results

    def delete_node(self, label: str, properties: Dict[str, Any],
                    detach: bool = True) -> Dict[str, Any]:
        """
        Delete a node and optionally its relationships.

        Args:
            label: Node label
            properties: Properties to match the node
            detach: If True, also delete all relationships (default: True)

        Returns:
            Summary information about the operation
        """
        selection = "{" + ", ".join([f"{k}: $properties.{k}" for k in properties]) + "}"

        detach_clause = "DETACH " if detach else ""
        query = f"""
            MATCH (n:{label} {selection})
            {detach_clause}DELETE n
        """
        records, summary, keys = self.execute_query(query, {"properties": properties})

        self.logger.info(f"Deleted {summary.counters.nodes_deleted} node(s)")
        return {
            "nodes_deleted": summary.counters.nodes_deleted,
            "relationships_deleted": summary.counters.relationships_deleted,
            "time_ms": summary.result_available_after
        }

    def update_node(self, label: str, match_props: Dict[str, Any],
                    update_props: Dict[str, Any]) -> Dict[str, Any]:
        """
        Update properties of an existing node.

        Args:
            label: Node label
            match_props: Properties to match the node
            update_props: Properties to update

        Returns:
            Summary information about the operation
        """
        selection = "{" + ", ".join([f"{k}: $match_props.{k}" for k in match_props]) + "}"

        query = f"""
            MATCH (n:{label} {selection})
            SET n += $update_props
            RETURN n
        """
        records, summary, keys = self.execute_query(
            query,
            {"match_props": match_props, "update_props": update_props}
        )

        self.logger.info(f"Updated {summary.counters.properties_set} properties")
        return {
            "properties_set": summary.counters.properties_set,
            "time_ms": summary.result_available_after
        }

    def run_cypher(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Run a custom Cypher query and return results as list of dictionaries.

        Args:
            query: Custom Cypher query
            parameters: Query parameters

        Returns:
            List of records as dictionaries
        """
        records, summary, keys = self.execute_query(query, parameters, routing="w")
        results = [record.data() for record in records]

        self.logger.info(f"Query returned {len(results)} record(s) in {summary.result_available_after}ms")
        return results

    def get_node_count(self, label: Optional[str] = None) -> int:
        """
        Get count of nodes, optionally filtered by label.

        Args:
            label: Optional node label to filter by

        Returns:
            Number of nodes
        """
        if label:
            query = f"MATCH (n:{label}) RETURN count(n) as count"
        else:
            query = "MATCH (n) RETURN count(n) as count"

        results = self.run_cypher(query)
        return results[0]["count"] if results else 0

    def get_relationship_count(self, rel_type: Optional[str] = None) -> int:
        """
        Get count of relationships, optionally filtered by type.

        Args:
            rel_type: Optional relationship type to filter by

        Returns:
            Number of relationships
        """
        if rel_type:
            query = f"MATCH ()-[r:{rel_type}]->() RETURN count(r) as count"
        else:
            query = "MATCH ()-[r]->() RETURN count(r) as count"

        results = self.run_cypher(query)
        return results[0]["count"] if results else 0
