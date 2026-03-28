import unittest
from unittest.mock import MagicMock, patch
from neo4j_retriever import Neo4jRetriever

class TestNeo4jRetriever(unittest.TestCase):
    def setUp(self):
        self.mock_driver = MagicMock()
        self.retriever = Neo4jRetriever(self.mock_driver)
        self.mock_session = self.mock_driver.session.return_value.__enter__.return_value

    def test_retrieve_enriched_context_logic(self):
        # Arrange
        mock_record1 = {
            "article": "Python",
            "source": "https://wiki.org/python",
            "section": "Einführung",
            "text": "Python ist eine Sprache.",
            "next_text": "Sie ist sehr populär.",
            "chunk_refs": ["Java", "Java", "C++"],
            "score": 0.95
        }
        mock_record2 = {
            "article": "C#",
            "source": "https://wiki.org/c_sharp",
            "section": "Einführung",
            "text": "C# ist eine Sprache.",
            "next_text": "Sie ist populär.",
            "chunk_refs": ["C", "C++"],
            "score": 0.94
        }
        self.mock_session.run.return_value = [mock_record1, mock_record2]

        with patch.object(Neo4jRetriever, '_get_article_urls') as mock_urls, \
             patch.object(Neo4jRetriever, '_get_article_abstract') as mock_abstract:
            
            mock_urls.return_value = {"C++": "https://wiki.org/c_plus_plus"}
            mock_abstract.return_value = "C++ kann ..."
            
            # Action 
            contexts, see_also = self.retriever.retrieve_enriched_context([0.1, 0.2])

            # Assert
            self.assertEqual(len(see_also), 1)
            self.assertEqual(see_also[0]['title'], "C++")

            self.assertEqual(len(contexts), 3)
            self.assertTrue(contexts[0].get('background'))
            self.assertIn("C++", contexts[0]['text'])

            self.assertEqual(contexts[1]['source'], "https://wiki.org/python")
            self.assertIn("Python", contexts[1]['hierarchy_path'])
            self.assertIn("Einführung", contexts[1]['hierarchy_path'])
            expected_text = "Python ist eine Sprache. Sie ist sehr populär."
            self.assertEqual(contexts[1]['text'], expected_text)

            self.assertEqual(contexts[2]['source'], "https://wiki.org/c_sharp")
            self.assertIn("C#", contexts[2]['hierarchy_path'])
            self.assertIn("Einführung", contexts[2]['hierarchy_path'])
            expected_text = "C# ist eine Sprache. Sie ist populär."
            self.assertEqual(contexts[2]['text'], expected_text)

    def test_context_top_k_limit(self):
        # Arrange
        mock_records = []
        for i in range(5):
            mock_records.append({
                "article": f"Art{i}",
                "source": f"src{i}",
                "section": f"Sec{i}",
                "text": f"Text{i}",
                "next_text": None,
                "chunk_refs": []
            })
        
        self.mock_session.run.return_value = mock_records
        
        # Action
        top_k_val = 2
        contexts, _ = self.retriever.retrieve_enriched_context([0.72], top_k=top_k_val)

        # Assert
        self.assertEqual(len(contexts), top_k_val)

    def test_reference_counting_ignores_top_k(self):
        # Arrange
        mock_records = [{"article": "A1", "source": "S1", "section": "P1", "text": "T1", "next_text": None, "chunk_refs": ["RefX"]}]
        for i in range(2, 4):
            mock_records.append({
                "article": f"Art{i}",
                "source": f"src{i}",
                "section": f"Sec{i}",
                "text": f"Text{i}",
                "next_text": None,
                "chunk_refs": ["Test"]
            })
        self.mock_session.run.return_value = mock_records

        with patch.object(Neo4jRetriever, '_get_article_urls') as mock_urls, \
             patch.object(Neo4jRetriever, '_get_article_abstract') as mock_abstract:
            
            mock_urls.return_value = {"Test": "url_Test"}
            
            # Action:
            _, see_also = self.retriever.retrieve_enriched_context([0.11], top_k=1)

            # Assert
            self.assertEqual(len(see_also), 1)
            self.assertEqual(see_also[0]['title'], "Test")

    def test_non_wiki_entry_found(self):
        # Arrange
        mock_record = [{"source": None, "text": f"Text", "chunk_source": "Source", "next_text": None, "chunk_refs": None}]
        
        self.mock_session.run.return_value = mock_record
        with patch.object(Neo4jRetriever, '_get_article_urls') as mock_urls, \
             patch.object(Neo4jRetriever, '_get_article_abstract') as mock_abstract:
            
            # Action
            contexts, _ = self.retriever.retrieve_enriched_context([0.787])

            # Assert
            self.assertEqual(len(contexts), 1)
            self.assertEqual(contexts[0]['source'], "Source")
            self.assertNotIn('hierarchy_path', contexts[0])

if __name__ == '__main__':
    unittest.main()