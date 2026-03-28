from dataclasses import dataclass
import hashlib
from typing import List, Dict, Set, Optional
import re
import wikitextparser as wtp
from transformers import AutoTokenizer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from backend.llm_interface import LLMInterface

@dataclass
class ChunkData:
    chunk_id: str
    sequence_index: int
    text: str
    references: List[Dict[str, str]]
    embedding: Optional[List[float]] = None

@dataclass
class StructuredParagraph:
    article_title: str
    article_url: str
    section_title: str
    hierarchy_path: List[str]
    level: int
    full_text: str
    chunks: List[ChunkData]

class ArticleProcessor:
    """Class to process articles, e.g., cleaning text or extracting information."""
    def __init__(self, articles: List[Dict], all_entities: Set[str], llm_interface: LLMInterface, wikidata_relations: List[Dict] = None):
        self.articles = articles
        self.all_entities = all_entities
        self.llm = llm_interface
        # building a lookup dictionary for faster access
        self.rel_lookup = {
            (rel['source'], rel['target']): rel['relation'] 
            for rel in wikidata_relations
        } if wikidata_relations else None
        # initialize text splitter
        tokenizer = AutoTokenizer.from_pretrained("intfloat/multilingual-e5-large")
        tokenizer.model_max_length = 100000 # avoid warnings about truncation. we just want to count tokens here
        self.text_splitter = RecursiveCharacterTextSplitter.from_huggingface_tokenizer(
            tokenizer,
            chunk_size=400, # we would leave more room for [CLS]/[SEP] Tokens (Limit ist 512) but we have to add buffer for wikilink markup initially
            chunk_overlap=50,
            separators=["\n\n", "\n", ".", " ", ""]
        )
        
    def enrich_chunks_with_embeddings(self, paragraphs: List[StructuredParagraph], existing_chunk_ids: Set[str], batch_size: int = 50):
        """
        Iterates over all paragraphs, collects all chunks contained therein,
        generates embeddings for their text contents in batches, and stores them
        in the chunk objects.

        Args:
            paragraphs (List[StructuredParagraph]): List of structured paragraphs to process.
            existing_chunk_ids (Set[str]): Set of chunk IDs that already exist in the database.
            batch_size (int, optional): Number of chunks to process in each batch. Defaults to 50.
        """
        # Collect all chunks
        all_chunks = []
        for p in paragraphs:
            all_chunks.extend(p.chunks)
        
        # Filter out chunks that already exist
        chunks_to_embed = [c for c in all_chunks if c.chunk_id not in existing_chunk_ids]
        total_chunks = len(chunks_to_embed)
        print(f"Start Embedding of {total_chunks} chunks in batches of {batch_size}...")

        # Iterate in batches only over unknown chunks
        for i in range(0, total_chunks, batch_size):
            batch_chunks = chunks_to_embed[i : i + batch_size]
            texts = [chunk.text for chunk in batch_chunks]
            try:
                vectors = self.llm.embed_batch(texts)
                if vectors and len(vectors) == len(batch_chunks):
                    # add embeddings to chunks
                    for j, vector in enumerate(vectors):
                        batch_chunks[j].embedding = vector
                else:
                    print(f"Error: Mismatch in vectors returned for batch starting at {i}")
                    
            except Exception as e:
                print(f"Exception during embedding batch starting at {i}: {e}")

        print("Embedding complete.")

    def reduce_sections_to_leafs(self) -> List[StructuredParagraph]:
        """
        Reduces a list of wikitextparser Section objects to only leaf sections,
        excluding certain unwanted sections.
        Extracts hierarchy information and chunks the text and creates structured paragraphs.
        
        Returns:
            List[StructuredParagraph]: A list of dictionaries representing leaf sections with hierarchy info.
        """
        leaf_sections = []
        for article in self.articles:
            # removing markup patterns for embedded files
            prepared_wikitext = self._remove_file_pattern(article['article_body']['wikitext'])
            # parsing the text with wikitextparser
            parsed_wikitext = wtp.parse(prepared_wikitext)
            sections = parsed_wikitext.sections
            excluded_sections = {"Siehe auch", "Einzelnachweise", "Weblinks", "Literatur"}
            hierarchy_stack = {}
            
            for section in sections:
                # Robust level extraction
                level = getattr(section, 'level', 0)

                title = self._clean_text(section.title) if section.title else ("Abstract" if level == 0 else "Untitled")
                
                # Skip unwanted sections
                if title in excluded_sections:
                    continue
                
                # Validation: Level should not be negative
                if level < 0:
                    print(f"Warning: Negative level {level} for section '{title}', skipping")
                    continue
                
                # Update hierarchy stack
                if level > 0:
                    hierarchy_stack[level] = title
                    hierarchy_stack = {k: v for k, v in hierarchy_stack.items() if k <= level}
                
                # Check if leaf
                if not self._has_subsections(section) or level == 0:            
                    # Build hierarchy info
                    hierarchy_path = [hierarchy_stack[l] for l in sorted(hierarchy_stack.keys()) if l < level]
                    # Chunking
                    chunks = self._get_chunk_data(article['name'], section)
                    # Create structured paragraph
                    structured_paragraph = StructuredParagraph(
                        article_title=article['name'],
                        article_url=article['url'],
                        section_title=title,
                        hierarchy_path=hierarchy_path,
                        level=level,
                        full_text=self._clean_text(section.contents),
                        chunks=chunks
                    )
                    leaf_sections.append(structured_paragraph)

        all_generated_ids = []
        for p in leaf_sections:
            for c in p.chunks:
                all_generated_ids.append(c.chunk_id)
            
        return leaf_sections, all_generated_ids
        
    def _get_chunk_data(self, article_title, section: wtp.Section) -> ChunkData:
        """
        Splits the paragraph content into chunks and creates ChunkData objects.

        Args:
            article_title (str): The title of the article.
            paragraph_content (str): The content of the paragraph to be chunked.
        
        Returns:
            ChunkData: The chunk data object.
        """
        # clean the section contents but leave wikilinks intact for reference processing
        clean_contents = self._clean_text(section.contents, replace_wikilinks=False)
        # process references (One-Pass Logic)
        chunks = self.text_splitter.split_text(clean_contents)
        chunk_data_list = []

        for idx, chunk in enumerate(chunks):
            # process references in the chunk
            parsed_content = wtp.parse(chunk)
            processed_references = []
            for link in parsed_content.wikilinks:
                target = link.target
                normalized_target = target[0].upper() + target[1:] if len(target) > 0 else target
                normalized_target = normalized_target.replace('_', ' ')
                # only interest in links to known entities
                if normalized_target not in self.all_entities:
                    continue
                anchor = link.text or link.target
                # check if there's a semantic relation
                # this way we create the semantic relations indirectly (map article relations to chunks within articles). 
                # we may lose some of the semantic relations this way, but the graph remains less complex
                # Another approach would be to create them between article nodes.
                relation_name = self.rel_lookup.get((article_title, normalized_target))
                is_semantic = bool(relation_name)
                final_relation = relation_name if is_semantic else "MENTIONS"

                processed_references.append({
                    "target_page": normalized_target,
                    "anchor_text": anchor,
                    "relation_type": final_relation,
                    "is_semantic_fact": is_semantic
                })
            # create ChunkData object with demerministic chunk_id (important for deduplication)
            chunk_hash = hashlib.md5(chunk.encode('utf-8')).hexdigest()
            chunk_id = f"chunk_{chunk_hash}_{idx}"
            chunk_data = ChunkData(
                chunk_id=chunk_id,
                sequence_index=idx,
                text=wtp.remove_markup(chunk),
                references=processed_references
            )
            chunk_data_list.append(chunk_data)
        
        return chunk_data_list
    
    def _clean_text(self, text: str, replace_wikilinks=True) -> str:
        """Helper function to clean text by removing references and markup."""
        if not text: return ""
        # remove references
        text = re.sub(r'<ref[^>]*>.*?</ref>|<ref[^/>]*/>', '', text, flags=re.DOTALL | re.IGNORECASE)
        # leave wikilinks intact for relationship processing
        return wtp.remove_markup(text, replace_wikilinks=replace_wikilinks).strip()

    def _has_subsections(self, section: wtp.Section) -> bool:
        """Checks if a section has subsections."""
        try:
            return len(section.sections) > 2
        except (AttributeError, TypeError):
            return False
    def _remove_file_pattern(self, wikitext:str) -> str:
        """
        Removes Wikipedia file embeddings in the format [[Datei:...]]
        with correct bracket matching.

        Args:
            wikitext (str): The Wikitext to be cleaned.

        Returns:
            str: Text without file embeddings.
        """
        result = []
        i = 0
        
        while i < len(wikitext):
            # check for the start of [[Datei:
            if wikitext[i:i+8] == '[[Datei:':
                # count the brackets
                bracket_count = 2  # starting with [[
                j = i + 2
                
                while j < len(wikitext) and bracket_count > 0:
                    if wikitext[j:j+2] == '[[':
                        bracket_count += 2
                        j += 2
                    elif wikitext[j:j+2] == ']]':
                        bracket_count -= 2
                        j += 2
                    else:
                        j += 1
                
                # skip the entire [[Datei:...]] pattern
                i = j
            else:
                result.append(wikitext[i])
                i += 1
        
        cleaned_text = ''.join(result)
        
        # remove extra spaces
        cleaned_text = re.sub(r' +', ' ', cleaned_text)
        
        # reduce more than 2 consecutive newlines to a maximum of 2
        cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)
        
        return cleaned_text
