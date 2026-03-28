class Neo4jRetriever:
    
    def __init__(self, driver, search_depth=12):
        """
        Initialize the retriever with a Neo4j driver.

        Parameters
        ----------
        driver : neo4j.Driver
            Active Neo4j database driver instance.
        """
        self.driver = driver
        self.search_depth = search_depth

    def retrieve_enriched_context(self, query_vector: list[float], top_k: int = 5, threshold: float = 0.9):
        """
        Retrieve chunks via vector search, filtered by threshold, and enrich with 
        hierarchical metadata, sequential context, and top-reference abstracts.

        Parameters
        ----------
        query_vector : list[float]
            Embedding vector of the user query.
        top_k : int, optional
            Max number of similar chunks to return (default: 5).
        threshold : float, optional
            Minimum similarity score for a chunk to be included (default: 0.65).

        Returns
        -------
        tuple(list[dict], list[str])
            List of context dictionaries and a sorted list of related articles.
        """

        query = """
        CALL db.index.vector.queryNodes('chunk_embeddings_idx', $depth, $query_vector)
        YIELD node AS chunk, score
        WHERE score >= $threshold

        // Pfad zum Artikel finden
        OPTIONAL MATCH (art:Article)-[:HAS_SECTION|HAS_SUBSECTION|HAS_PARAGRAPH*1..3]->(p:ParagraphNode)-[:HAS_CHUNK]->(chunk)

        // Nächsten Chunk für Textfluss
        OPTIONAL MATCH (chunk)-[:NEXT]->(next_chunk)

        // Alle Referenzen des Chunks sammeln
        OPTIONAL MATCH (chunk)-[:REFERENCES]->(ref:Article)

        RETURN 
            art.title AS article,
            art.url AS source,
            p.title AS section,
            chunk.contents AS text,
            chunk.source AS chunk_source,
            next_chunk.contents AS next_text,
            collect(DISTINCT ref.title) AS chunk_refs,
            score
        ORDER BY score DESC
        """

        with self.driver.session() as session:
            results = session.run(query, query_vector=query_vector, depth=self.search_depth, threshold=threshold)

            contexts = []
            all_references_count = {}

           # 1. Count references for all results and add the top_k results to the context
            for i, record in enumerate(results):
                if record["chunk_refs"]:
                    for r_title in set(record["chunk_refs"]):
                        all_references_count[r_title] = all_references_count.get(r_title, 0) + 1

                if i < top_k:
                    text = record["text"]
                    if record["next_text"]:
                        text += " " + record["next_text"]

                    if record['source'] is not None and record['article'] is not None:
                        # Wiki entry
                        contexts.append({
                            "source": record['source'],
                            "hierarchy_path": f"{record['article']} > {record['section']}",
                            "text": text
                        })
                    else:
                        # Some other entry
                        contexts.append({
                            "source": record['chunk_source'],
                            "text": text
                        })

            # 2. Sort the "See also" list (by frequency of mentions)
            sorted_see_also = sorted(all_references_count.keys(), 
                                     key=lambda x: all_references_count[x], 
                                     reverse=True)
            # At least mentioned two times
            sorted_see_also = [ref for ref in sorted_see_also if all_references_count[ref] > 1]
            # Use url as source
            if len(sorted_see_also) > 0:
                url_map = self._get_article_urls(sorted_see_also)
                sorted_see_also = [{"title": t, "source": url_map.get(t, "Keine Angabe")} for t in sorted_see_also]

                # 2. Add the abstract of the top reference as an extra chunk.
                top_ref_title = sorted_see_also[0]["title"]
                top_ref_abstract = self._get_article_abstract(top_ref_title)

                if top_ref_abstract:
                    contexts.insert(0, {
                        "source": sorted_see_also[0]["source"],
                        "hierarchy_path": top_ref_title,
                        "text": top_ref_abstract,
                        "background": True
                    })

            return contexts, sorted_see_also
        
    def _get_article_urls(self, titles: list[str]) -> dict[str, str]:
        """Retrieves URLs for a list of article titles."""
        query = "MATCH (a:Article) WHERE a.title IN $titles RETURN a.title AS title, a.url AS url"
        with self.driver.session() as session:
            result = session.run(query, titles=titles)
            return {record["title"]: record["url"] for record in result}

    def _get_article_abstract(self, title):
        """ Searches Article -> ParagraphNode 'Abstract' -> First Chunk """
        query = """
        MATCH (a:Article {title: $title})-[:HAS_PARAGRAPH|HAS_SECTION*1..2]->(p:ParagraphNode)
        WHERE p.title = 'Abstract'
        MATCH (p)-[:HAS_CHUNK]->(c:Chunk)
        RETURN c.contents AS contents
        LIMIT 1
        """
        with self.driver.session() as session:
            res = session.run(query, title=title).single()
            return res["contents"] if res else None
