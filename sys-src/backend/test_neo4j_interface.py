# File was refactored by: Gemini 3 Pro Preview
import unittest
import sys
import os
from neo4j.exceptions import Neo4jError, ClientError
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from neo4j_interface import Neo4jDatabase


class TestNeo4jIntegration(unittest.TestCase):
    """
    Integration tests running against a REAL local Neo4j instance.
    WARNING: This will wipe data in the specified database during tests.
    """

    def setUp(self):
        """Set up connection and CLEAN the database before every test."""
        self.uri = "neo4j://localhost:7687"
        self.username = "neo4j"
        self.password = "BDT!Neo4jPassword123"
        self.database = "neo4j"

        self.db = Neo4jDatabase(
            uri=self.uri,
            username=self.username,
            password=self.password,
            database=self.database
        )
        self.db.connect()

        # CLEAN SLATE: Delete all nodes/relationships before each test
        self.db.execute_query("MATCH (n) DETACH DELETE n")

    def tearDown(self):
        """Close connection after test."""
        if self.db:
            self.db.close()

    # ========================================================================
    # CONNECTION TESTS
    # ========================================================================

    def test_connect_success(self):
        """Test that we can verify connectivity to the real DB."""
        # verify_connectivity() is called inside connect()
        # If this raises no error, we are good.
        try:
            self.db.driver.verify_connectivity()
        except Exception as e:
            self.fail(f"Connection to real database failed: {e}")

    def test_connect_failure_wrong_password(self):
        """Test connection failure with real invalid credentials."""
        bad_db = Neo4jDatabase(self.uri, self.username, "wrong_password", self.database)

        # Real Neo4j throws the error upon the first interaction (connect/verify)
        with self.assertRaises(Neo4jError):
            bad_db.connect()

    def test_context_manager(self):
        """Test the 'with db.session()' functionality."""
        # Close the existing connection to ensure the context manager opens it
        self.db.close()

        with self.db.session() as s:
            # Verify we can perform operations inside the block
            s.create_node("ContextTest", {"val": 1})

        # Verify persistence after block closes
        self.db.connect()
        count = self.db.get_node_count("ContextTest")
        self.assertEqual(count, 1)

    # ========================================================================
    # BASIC OPERATIONS (CREATE, READ)
    # ========================================================================

    def test_create_and_find_node(self):
        """Test creating a real node and finding it."""
        props = {"name": "Alice", "age": 30}

        # 1. Create
        result = self.db.create_node("Person", props)
        self.assertEqual(result["nodes_created"], 1)

        # 2. Find to verify persistence
        nodes = self.db.find_nodes("Person", {"name": "Alice"})
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0]["age"], 30)

    def test_find_nodes_variations(self):
        """Test finding nodes with limits and without specific properties."""
        # Create 3 nodes
        for i in range(3):
            self.db.create_node("Batch", {"id": i})

        # 1. Test finding ALL nodes of a label (no properties dict)
        # Covers the 'else' branch in find_nodes where properties is None
        all_nodes = self.db.find_nodes("Batch")
        self.assertEqual(len(all_nodes), 3)

        # 2. Test LIMIT
        # Covers the limit clause construction
        limited_nodes = self.db.find_nodes("Batch", limit=2)
        self.assertEqual(len(limited_nodes), 2)

    def test_merge_node(self):
        """Test MERGE logic on real DB."""
        # 1. First merge creates the node
        res1 = self.db.merge_node("UniquePerson", {"email": "test@test.com"})
        self.assertEqual(res1["nodes_created"], 1)

        # 2. Second merge should match it, not create a new one
        res2 = self.db.merge_node("UniquePerson", {"email": "test@test.com"})
        self.assertEqual(res2["nodes_created"], 0)

        # Verify we still only have 1 node
        count = self.db.get_node_count("UniquePerson")
        self.assertEqual(count, 1)

    # ========================================================================
    # RELATIONSHIP TESTS
    # ========================================================================

    def test_create_relationship(self):
        """Test creating nodes and a relationship between them."""
        # 1. Create two nodes
        self.db.create_node("Person", {"name": "Alice"})
        self.db.create_node("Person", {"name": "Bob"})

        # 2. Create relationship
        res = self.db.create_relationship(
            from_label="Person", from_props={"name": "Alice"},
            to_label="Person", to_props={"name": "Bob"},
            rel_type="KNOWS",
            rel_props={"since": 2023}
        )
        self.assertEqual(res["relationships_created"], 1)

        # 3. Verify via Cypher
        results = self.db.run_cypher(
            "MATCH (a:Person {name: 'Alice'})-[r:KNOWS]->(b:Person {name: 'Bob'}) RETURN r.since as since"
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["since"], 2023)

    def test_relationship_counts_and_no_props(self):
        """
        Test counting relationships and creating a relationship WITHOUT properties.
        This covers the 'else' branch in create_relationship for rel_props.
        """
        self.db.create_node("A", {"id": 1})
        self.db.create_node("B", {"id": 1})

        # Create without properties
        self.db.create_relationship("A", {"id": 1}, "B", {"id": 1}, "LINKS")

        # Test Total Count
        self.assertEqual(self.db.get_relationship_count(), 1)

        # Test Filtered Count
        self.assertEqual(self.db.get_relationship_count("LINKS"), 1)
        self.assertEqual(self.db.get_relationship_count("OTHER"), 0)

    # ========================================================================
    # UPDATE AND DELETE
    # ========================================================================

    def test_update_node(self):
        """Test updating properties."""
        self.db.create_node("Product", {"id": 1, "price": 100})

        # Update
        res = self.db.update_node(
            label="Product",
            match_props={"id": 1},
            update_props={"price": 150, "currency": "USD"}
        )
        self.assertEqual(res["properties_set"], 2)

        # Verify
        node = self.db.find_nodes("Product", {"id": 1})[0]
        self.assertEqual(node["price"], 150)
        self.assertEqual(node["currency"], "USD")

    def test_delete_node_detach_success(self):
        """Test deleting a node with detach=True (Default)."""
        self.db.create_node("Temp", {"val": 99})
        self.assertEqual(self.db.get_node_count("Temp"), 1)

        res = self.db.delete_node("Temp", {"val": 99}, detach=True)
        self.assertEqual(res["nodes_deleted"], 1)
        self.assertEqual(self.db.get_node_count("Temp"), 0)

    def test_delete_node_detach_fail(self):
        """Test that deleting a node with existing relationships fails if detach=False."""
        # 1. Setup node with relationship
        self.db.create_node("A", {"id": 1})
        self.db.create_node("B", {"id": 2})
        self.db.create_relationship("A", {"id": 1}, "B", {"id": 2}, "REL")

        # 2. Try delete A without detach (should fail because it has edges)
        # This covers the branch where detach_clause is empty string
        with self.assertRaises(ClientError):
            self.db.delete_node("A", {"id": 1}, detach=False)

    # ========================================================================
    # ERROR HANDLING
    # ========================================================================

    def test_syntax_error_handling(self):
        """Send a bad query to the real DB and ensure it's handled."""
        # "RETUR" is a typo, should be "RETURN"
        bad_query = "MATCH (n) RETUR n"

        with self.assertRaises(Neo4jError):
            self.db.execute_query(bad_query)

    # ========================================================================
    # CUSTOM QUERY & COUNTS
    # ========================================================================

    def test_run_cypher_parameters(self):
        """Test running raw cypher with params."""
        self.db.create_node("Item", {"name": "Box", "color": "Red"})

        results = self.db.run_cypher(
            "MATCH (n:Item) WHERE n.color = $color RETURN n.name as name",
            {"color": "Red"}
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Box")

    def test_counts(self):
        """Test helper count functions."""
        self.assertEqual(self.db.get_node_count(), 0)

        self.db.create_node("A", {})
        self.db.create_node("A", {})
        self.db.create_node("B", {})

        self.assertEqual(self.db.get_node_count(), 3)
        self.assertEqual(self.db.get_node_count("A"), 2)
        self.assertEqual(self.db.get_node_count("B"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)