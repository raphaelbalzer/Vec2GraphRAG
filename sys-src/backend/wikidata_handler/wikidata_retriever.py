import requests
import time
from typing import List, Dict, Set, Tuple

class WikidataRetriever:
    """Class to retrieve Wikidata relations for articles in a specified category."""
    def __init__(self, category_name: str):
        self.category_name = category_name
        self.wikidata_url = "https://query.wikidata.org/sparql"
        self.wikipedia_api_url = "https://de.wikipedia.org/w/api.php"
        self.headers = {"User-Agent": "RAG-Graph-Builder/1.0 (verynice.email@example.com)"}

    def _get_category_members(self) -> List[str]:
        """
        Retrieves article titles directly from the Wikipedia API.

        Returns:
            List[str]: A list of article titles in the specified category.
        """
        print(f"Lade Artikel-Liste für '{self.category_name}' von Wikipedia...")
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": f"Kategorie:{self.category_name}",
            "cmtype": "page",
            "cmlimit": "max",
            "format": "json",
        }
        
        titles = []
        while True:
            try:
                response = requests.get(self.wikipedia_api_url, params=params, headers=self.headers).json()
                if "query" in response:
                    for member in response["query"]["categorymembers"]:
                        titles.append(member["title"])
                
                if "continue" in response:
                    params["cmcontinue"] = response["continue"]["cmcontinue"]
                else:
                    break
            except Exception as e:
                print(f"Fehler beim Laden der Kategorie-Mitglieder: {e}")
                break
        
        print(f"Gefunden: {len(titles)} Artikel in der Kategorie.")
        return titles

    def get_wikidata(self, batch_size=50) -> List[Dict]:
        """
        Retrieves Wikidata relations for all articles in the specified category in batches.
        Args:
            batch_size (int): Number of articles to process in each batch.
        
        Returns:
            List[Dict]: A list of dictionaries containing source, target, and relation.
        """
        all_titles = self._get_category_members()
        all_relations = []
        
        total = len(all_titles)
        if total == 0:
            return []

        # Batch-processing against timeouts
        for i in range(0, total, batch_size):
            batch_titles = all_titles[i : i + batch_size]
            print(f"Lade Wikidata-Relationen für Batch {i//batch_size + 1}/{(total//batch_size)+1}...")
            
            # Escape titles
            escaped_titles = ' '.join([f'"{t.replace('"', '\\"')}"@de' for t in batch_titles])
            # escaped_titles = ' '.join(['"{}"@de'.format(t.replace('"', '\\"')) for t in batch_titles])


            # Define SPARQL query
            query = f"""
            SELECT ?sourceTitle ?propertyLabel ?targetTitle WHERE {{
                # 1. Whitelist of titles
                VALUES ?sourceTitle {{ {escaped_titles} }}
                
                # 2. Find source item
                ?srcArticle schema:about ?item ;
                            schema:isPartOf <https://de.wikipedia.org/> ;
                            schema:name ?sourceTitle .
                
                # 3. Find relations
                ?item ?prop ?linkTo .
                
                # Only direct properties (no metadata nodes)
                FILTER(STRSTARTS(STR(?prop), "http://www.wikidata.org/prop/direct/"))
                
                # 4. Find target titles
                ?targetArticle schema:about ?linkTo ;
                               schema:isPartOf <https://de.wikipedia.org/> ;
                               schema:name ?targetTitle .
                
                # 5. FILTER: Exclude categories
                FILTER(!STRSTARTS(?targetTitle, "Kategorie:"))
                
                # 6. FILTER: Exclude unwanted properties
                FILTER(?prop NOT IN (
                    wdt:P31,    # Instanz von (zu generisch)
                    wdt:P131,   # liegt in der Verwaltungseinheit
                    wdt:P2936,  # genutzte Sprache
                    wdt:P407,   # Sprache des Werks
                    wdt:P103,   # Muttersprache
                    wdt:P1412,  # gesprochene Sprachen
                    wdt:P6104,  # betreut von WikiProjekt
                    wdt:P551,   # Wohnsitz
                    wdt:P27,    # Staatsangehörigkeit
                    wdt:P495,   # Ursprungsland
                    wdt:P159,   # Hauptverwaltung
                    wdt:P69,    # Bildungseinrichtung
                    wdt:P19,    # Geburtsort
                    wdt:P937,   # Wirkungsort
                    wdt:P17     # Staat
                ))

                # Fetch labels
                BIND(IRI(REPLACE(STR(?prop), "http://www.wikidata.org/prop/direct/", "http://www.wikidata.org/entity/")) AS ?property)
                SERVICE wikibase:label {{ bd:serviceParam wikibase:language "de,en". ?property rdfs:label ?propertyLabel . }}
            }}
            """
            
            # Retry mechanism (Against Rate Limiting / 504 errors)
            success = False
            for attempt in range(3):
                try:
                    r = requests.get(self.wikidata_url, params={'format': 'json', 'query': query}, headers=self.headers, timeout=30)
                    r.raise_for_status()
                    data = r.json()
                    
                    for result in data["results"]["bindings"]:
                        all_relations.append({
                            "source": result["sourceTitle"]["value"],
                            "target": result["targetTitle"]["value"],
                            "relation": result["propertyLabel"]["value"]
                        })
                    success = True
                    break
                except Exception as e:
                    print(f"  Warnung: Batch {i} fehlgeschlagen (Versuch {attempt+1}/3). Fehler: {e}")
                    if attempt < 2:
                        time.sleep(2)
            
            if not success:
                print(f"  Fehler: Batch {i} konnte nach 3 Versuchen nicht geladen werden.")

        print(f"Fertig. Insgesamt {len(all_relations)} Beziehungen gefunden.")
        return all_relations
        
    def get_all_entities(self) -> Tuple[Set[str], Set[str]]:
        """
        Retrieves all entities (article titles) from the specified category for referencing and downloading.

        Returns:
            Tuple[Set[str], Set[str]]: A tuple containing two sets:
                - entities_to_reference: Titles to be used for creating references.
                - entities_to_download: Titles to be downloaded as articles.
        """
        titles = self._get_category_members()
        # defining to entitiy sets: one for referencing, one for downloading
        # wikimedia api expects underscores instead of spaces in article names
        # references usually don't have underscores but well leave them just in case
        entities_to_reference = set()
        entities_to_download = set()
        for t in titles:
            entities_to_reference.add(t)
            entities_to_reference.add(t.replace(' ', '_'))
            entities_to_download.add(t.replace(' ', '_'))
        return entities_to_reference, entities_to_download
