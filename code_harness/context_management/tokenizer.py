"""One local estimate for history and tool budgets across all providers."""
import tiktoken


def _encoding():
    # tiktoken loads the encoding once and caches it by name.
    return tiktoken.get_encoding("o200k_base")


def count_tokens(text: str) -> int:
    return len(_encoding().encode_ordinary(text))


def truncate_text(text: str, max_tokens: int, marker: str, suffix="", *, tail_fraction=0.5) -> str:
    """Keep both ends of the text and include the marker and suffix in the budget."""
    encoding = _encoding()
    tokens = encoding.encode_ordinary(text)
    if len(tokens) <= max_tokens:
        return text

    available = max_tokens - count_tokens(marker) - count_tokens(suffix)
    if available < 0 and suffix:
        raise ValueError("Tool output preview limit is too small to include its read path")
    if available <= 0 and not suffix:
        return encoding.decode(tokens[:max(0, max_tokens)], errors="ignore")

    # A token boundary can split a Unicode character. Recheck the joined preview
    # because the tokens next to the marker can change.
    while available >= 0:
        tail_size = int(available * tail_fraction)
        head = encoding.decode(tokens[:available - tail_size], errors="ignore")
        tail = encoding.decode(tokens[len(tokens) - tail_size:], errors="ignore")
        preview = head + marker + tail + suffix
        excess = count_tokens(preview) - max_tokens
        if excess <= 0:
            return preview
        available -= excess
    return suffix


def split_text(text: str, max_tokens: int):
    """Split oversized summary inputs without losing partial Unicode characters."""
    encoding = _encoding()
    tokens = encoding.encode_ordinary(text)
    start = 0
    while start < len(tokens):
        end = min(start + max_tokens, len(tokens))
        while end > start:
            try:
                part = encoding.decode(tokens[start:end], errors="strict")
                break
            except UnicodeDecodeError:
                end -= 1
        else:
            raise ValueError("Token budget is too small for a single character")
        yield part
        start = end
