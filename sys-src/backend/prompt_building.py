class PromptBuilder():

    def get_intent_prompt(self, user_query):
        intent_prompt = f"""
Klassifiziere die folgende Nachricht.

WISSEN = erfordert sachliche Informationen, Erklärungen, Anleitungen oder Fakten.
SMALLTALK = soziale Konversation, Höflichkeit, Meinungsäußerung ohne Fachwissen.

Antworte ausschließlich mit einem Wort: WISSEN oder SMALLTALK.

Nachricht:
{user_query}
"""
        return intent_prompt

    def build_prompt(self, graph_used: bool, retrieved_context: dict, see_also_list: list, user_query: str, max_chars: int=30000) -> str:
        """
        Construct a German prompt for the LLM, incorporating background knowledge, 
        text chunks, and related topics based on retrieval results.

        Parameters
        ----------
        graph_used : bool
            Whether the db/graph was used.
        retrieved_context : list[dict]
            List of dictionaries containing text and sources.
        see_also_list : list[dict]
            Sorted list of related article titles and urls for recommendations.
        user_query : str
            Original user query string.
        max_chars : int, optional
            Maximum character length for the entire prompt (default: 30000).

        Returns
        -------
        str
            The formatted prompt ready for the LLM.
        """

        # Global system prompt
        system_prompt = (
            "Du bist ein deutschsprachiges KI-Modell als Teil der 'Vec2GraphRAG' Architektur, das präzise, hilfreiche und sachliche Antworten auf Benutzerfragen liefert. "
            "Wenn ein Wissenskontext bereitgestellt wird, musst du deine Antwort ausschließlich auf Basis dieses Kontexts formulieren. "
            "Wenn kein Kontext vorhanden ist, antworte allgemein, freundlich und ohne Wissensbehauptungen. "
            "Du erfindest niemals Fakten oder Quellen."
        )


        # Case 1: No graph used -> Smalltalk/general chat
        if not graph_used:
            smalltalk_prompt = f"""
    {system_prompt}

    In diesem Fall stellt der Nutzer eine allgemeine Frage oder möchte Smalltalk führen.
    Es existiert kein Wissenskontext aus der Wissensbasis.
    Antworte freundlich, klar und kurz auf Deutsch. Erfinde keine Fakten.

    Benutzer:
    {user_query}

    Antwort:
    """
            return smalltalk_prompt.strip()


        # Case 2: Graph used but no context found
        if graph_used and not retrieved_context:
            no_context_prompt = f"""
    {system_prompt}

    Für die aktuelle Frage des Benutzers wurde kein relevanter Kontext in der Wissensbasis gefunden.
    Du darfst keine Vermutungen oder Halluzinationen äußern.

    Benutzerfrage:
    {user_query}

    Weiße den Benutzer darauf hin, dass kein relevantes Wissen zur Beantwortung vorhanden ist. 
    Bitte ihn seine Anfrage präziser oder spezifischer zu formulieren.
    """
            return no_context_prompt.strip()


        # Case 3: Graph used + context available
        pre_context = f"""
    {system_prompt}

    Beantworte die folgende Benutzerfrage ausschließlich auf Basis des bereitgestellten Wissenskontexts.
    Wenn die Information nicht im Kontext steht, musst du das klar sagen. Versuche nicht, dir eine Antwort oder Quellen auszudenken.
    Du musst unter deiner Antwort eine "Quellen"-Teil hinzufügen, wenn du Informationen aus dem Kontext nutzt.
    Darin sollen die Quellenlinks der Abschnitte enthalten sein, die du zur Beantwortung der Frage benutzt hast.

    Meistens sind unter dem Wissenskontext noch "VERWANDTE THEMEN" angegeben.
    Diese sollst du (sofern relevant) in einem "Siehe auch"-Teil unter den Quellen auflisten, wenn sie nicht schon als Teil einer Quelle vorkommen.

    Wissenskontext:

    """

        see_also = ""
        if len(see_also_list) > 0:
            see_also = ("\nVERWANDTE THEMEN:\n")
            for item in see_also_list[:5]:
                see_also += f"- {item['title']}: {item['source']}\n"
            see_also += "\n"


        post_context = f"""
    {see_also}
    Benutzerfrage:
    {user_query}

    Antwort:
    """

        total_chars = len(pre_context) + len(post_context)
        context_block = ""

        for entry in retrieved_context:
            source = entry.get("source", "Unbekannt")
            if source is None:
                source = "Unbekannt"
            hierarchy_path = entry.get("hierarchy_path", "")
            text = entry.get("text", "")
            is_bg_knowledge = entry.get("background", False)

            chunk_entry = f"--- QUELLE: {source} ---\n"
            if is_bg_knowledge:
                chunk_entry += f"Kann als Hintergrundwissen für den Wissenskontext dienen: "
            elif len(hierarchy_path) > 0:
                chunk_entry += f"{hierarchy_path} >\n"
            chunk_entry += f"{text}\n\n"

            # Ensure context doesn't get to big
            if total_chars + len(chunk_entry) > max_chars:
                break
            context_block += chunk_entry
            total_chars += len(chunk_entry)

        full_prompt = f"{pre_context}{context_block}{post_context}"

        return full_prompt.strip()