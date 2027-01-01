import unicodedata
from collections.abc import Callable, Sequence


def fold(text: str) -> str:
    without_accents = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return without_accents.casefold()


def normalized_name(name: str) -> str:
    return " ".join(fold(name).split())


def matching(items: Sequence, query: str | None, texts: Callable[..., tuple[str | None, ...]]) -> Sequence:
    needle = fold((query or "").strip())
    if not needle:
        return items
    return [item for item in items if any(needle in fold(text or "") for text in texts(item))]
