import json

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from code_harness.context_management.pre_processing import TOOL_OUTPUT_LIMIT
from code_harness.context_management.tokenizer import count_tokens, truncate_text

SNIPPET_TOKENS = 256


def run_web_search(query: str, max_results: int = 5) -> str:
    if not isinstance(query, str) or not query.strip():
        return "Error: query must be a non-empty string"
    if type(max_results) is not int or not 1 <= max_results <= 10:
        return "Error: max_results must be an integer between 1 and 10"

    try:
        hits = DDGS().text(query.strip(), max_results=max_results)
        results = []
        for rank, hit in enumerate(hits[:max_results], start=1):
            results.append({
                "rank": rank,
                "title": hit.get("title") or "",
                "url": hit["href"],
                "snippet": truncate_text(
                    hit.get("body") or "", SNIPPET_TOKENS, " ... ", tail_fraction=0.25
                ),
            })

        # Keep whole results if long URLs would otherwise split the JSON preview.
        output = json.dumps(results, ensure_ascii=False)
        while count_tokens(output) > TOOL_OUTPUT_LIMIT:
            results.pop()
            output = json.dumps(results, ensure_ascii=False)
        return output
    except DDGSException as e:
        if str(e) == "No results found.":
            return "[]"
        return f"Error: {e}"
    except Exception as e:
        return f"Error: {e}"
