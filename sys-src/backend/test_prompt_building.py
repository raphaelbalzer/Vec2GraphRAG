import unittest
from prompt_building import PromptBuilder

class TestPromptBuilder(unittest.TestCase):
    def setUp(self):
        self.builder = PromptBuilder()
        self.user_query = "Was ist KI?"

    def test_get_intent_prompt(self):
        prompt = self.builder.get_intent_prompt(self.user_query)
        self.assertIn(self.user_query, prompt)
        self.assertIn("WISSEN", prompt)
        self.assertIn("SMALLTALK", prompt)

    def test_build_prompt_smalltalk(self):
        prompt = self.builder.build_prompt(
            graph_used=False, 
            retrieved_context=[], 
            see_also_list=[], 
            user_query=self.user_query
        )
        self.assertIn("deutschsprachiges KI-Modell", prompt) # System Prompt
        self.assertIn("Smalltalk", prompt)
        self.assertIn(self.user_query, prompt)

    def test_build_prompt_no_context_found(self):
        prompt = self.builder.build_prompt(
            graph_used=True, 
            retrieved_context=[], 
            see_also_list=[], 
            user_query=self.user_query
        )
        self.assertIn("deutschsprachiges KI-Modell", prompt) # System Prompt
        self.assertIn("kein relevanter Kontext", prompt)
        self.assertIn(self.user_query, prompt)

    def test_build_prompt_with_full_context(self):
        retrieved_context = [
            {
                "source": "https://wiki.org/ml",
                "text": "Machine Learning (ML).",
                "background": True,
                "hierarchy_path": "ML > Abkürzung"
            },
            {
                "source": "https://wiki.org/ki",
                "text": "Künstliche Intelligenz (KI).",
                "hierarchy_path": "KI > Abkürzung"
            },
            {
                "source": "https://wiki.org/ai",
                "text": "Artificial Intelligence (AI).",
                "hierarchy_path": "KI > Englisch"
            }
        ]
        see_also = [{"title": "ML", "source": "https://wiki.org/ml"}]

        prompt = self.builder.build_prompt(
            graph_used=True,
            retrieved_context=retrieved_context,
            see_also_list=see_also,
            user_query=self.user_query
        )

        self.assertIn("deutschsprachiges KI-Modell", prompt) # System Prompt
        
        self.assertIn("Hintergrundwissen", prompt)
        self.assertIn("Machine Learning", prompt)
        
        self.assertIn("KI > Abkürzung", prompt)
        self.assertIn("Künstliche Intelligenz", prompt)
        self.assertIn("QUELLE: https://wiki.org/ki", prompt)

        self.assertIn("KI > Englisch", prompt)
        self.assertIn("Artificial Intelligence", prompt)
        self.assertIn("QUELLE: https://wiki.org/ai", prompt)

        self.assertIn("VERWANDTE THEMEN:", prompt)
        self.assertIn("ML: https://wiki.org/ml", prompt)

        self.assertIn(self.user_query, prompt)

    def test_build_prompt_max_chars_truncation(self):
        retrieved_context = [
            {"source": "https://wiki.org/ki", "text": "KI ist in verschiedene Felder unterteilt. "},
            {"source": "S1", "text": "Sehr langer Text der nicht mehr erscheinen sollte. " * 100}
        ]
        
        limit = 3000 
        prompt = self.builder.build_prompt(
            graph_used=True,
            retrieved_context=retrieved_context,
            see_also_list=[],
            user_query=self.user_query,
            max_chars=limit
        )

        self.assertIn("deutschsprachiges KI-Modell", prompt) # System Prompt

        self.assertIn("KI ist in verschiedene Felder unterteilt. ", prompt)
        self.assertNotIn("Sehr langer Text der nicht mehr erscheinen sollte. ", prompt)
        self.assertTrue(len(prompt) <= limit)

        self.assertIn(self.user_query, prompt)

    def test_build_prompt_unknown_source_handling(self):
        retrieved_context = [{"source": None, "text": "Inhalt ohne Quelle"}]
        
        prompt = self.builder.build_prompt(
            graph_used=True,
            retrieved_context=retrieved_context,
            see_also_list=[],
            user_query=self.user_query
        )
        self.assertIn("QUELLE: Unbekannt", prompt)

if __name__ == '__main__':
    unittest.main()