import re
import unicodedata

_MOJIBAKE_MAP = {
    "â€\x94": "—",
    "â€\x93": "–",
    "â€\x99": "'",
    "â€\x9c": '"',
    "â€\x9d": '"',
    "Ã—": "×",
    "Â°": "°",
    "Â·": "·",
}
_PUA_RE = re.compile(r"[\uE000-\uF8FF]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_page_text(text: str) -> str:
    if not text:
        return ""
    for bad, good in _MOJIBAKE_MAP.items():
        text = text.replace(bad, good)
    text = unicodedata.normalize("NFKC", text)
    text = _PUA_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()

