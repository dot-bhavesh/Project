from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path

from db import init_db
from text_cleaner import clean_page_text

_STOPWORDS = {
    "the", "and", "for", "that", "with", "from", "this", "are", "was", "were",
    "been", "have", "has", "had", "into", "onto", "upon", "over", "under",
    "between", "through", "during", "before", "after", "above", "below",
    "then", "than", "when", "where", "which", "what", "who", "whom", "whose",
    "each", "every", "some", "such", "only", "also", "very", "can", "may",
    "will", "shall", "would", "could", "should", "not", "but", "all", "any",
    "both", "few", "more", "most", "other", "out", "off", "in", "on", "at",
    "to", "of", "is", "it", "as", "by", "an", "be", "or", "if", "we", "you",
}

_HEADING_RE = re.compile(
    r"^(?:(\d+(?:\.\d+){0,3})\s+([A-Z][A-Za-z0-9 ,:/()\-–—]{2,80})|([A-Z][A-Z0-9 ,:/()\-–—]{4,70}))$"
)
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")
_DEF_CUE_RE = re.compile(r"\b(is called|is defined as|defined as|refers to|means|law of|principle of)\b", re.I)
_MATH_CUE_RE = re.compile(r"[=≈<>→±×÷]|(?:\b[a-zA-Z0-9]+\s*/\s*[a-zA-Z0-9]+\b)")



_SYMBOL_STRIP_RE = re.compile(r"[~`^_*=<>|{}\[\]\\¥°•▪▫●◆◇■□]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_LEADING_MARKER_RE = re.compile(
    r"^(?:[•\-*+~]+\s*|(?:\(?[ivxlcdm]+\)?|[0-9]{1,3})[.)]\s*)+",
    re.I,
)
_CODE_BLOCK_RE = re.compile(
    r"(?:#include|#define|void\s+(?:setup|loop)|int\s+main|digital(?:write|read)|"
    r"analog(?:write|read)|pinmode|serial\.begin|liquidcrystal|lcd\d*|setcursor|"
    r"\b(?:gnd|vcc|pwm|trig|echo|baud|rpm|0x[0-9a-f]+)\b)",
    re.I,
)
_FORM_JUNK_RE = re.compile(
    r"(?:\.{3,}|_{3,}|\bname of the (?:theme|sub\s*theme|exhibit|participant|guide|teacher)\b|"
    r"\b(?:students?\s*sign|teacher\s*sign|signature of principal|strike off|enclose them in a separate)\b)",
    re.I,
)
_BAD_HEADING_RE = re.compile(
    r"^(?:ne\s+ae|en|n/?a|null|none|input\)?\s*\d*|page\s*\d+|"
    r"detailed\s+construction\s+and\s+explanation\s+of|sc/?st)$",
    re.I,
)

_OCR_WORD_FIXES = {
    "ofbreathalyzers": "of breathalyzers",
    "drunkdriving": "drunk driving",
    "aspecified": "a specified",
    "seanned": "scanned",
    "clectrical": "electrical",
    "e-mall": "e-mail",
    "modet": "model",
    "guidlines": "guidelines",
}


def _sanitize_text_line(raw: str) -> str:
    txt = str(raw or "")
    # Normalize common curly quotes/dashes and drop non-ASCII font/OCR glitches
    txt = (
        txt.replace("“", '"')
        .replace("”", '"')
        .replace("‘", "'")
        .replace("’", "'")
        .replace("–", "-")
        .replace("—", "-")
    )
    txt = "".join(ch if (ord(ch) < 128 and not ("\u0900" <= ch <= "\u097f")) else " " for ch in txt)
    for bad, good in _OCR_WORD_FIXES.items():
        txt = re.sub(rf"\b{re.escape(bad)}\b", good, txt, flags=re.I)
    txt = _LEADING_MARKER_RE.sub("", txt.strip())
    txt = _SYMBOL_STRIP_RE.sub(" ", txt)
    txt = re.sub(r"\s+([,.;:!?])", r"\1", txt)
    txt = _MULTI_SPACE_RE.sub(" ", txt).strip(" -:;,.|")
    return txt


def _is_valid_summary_bullet(bullet: str) -> bool:
    txt = _sanitize_text_line(bullet)
    if not txt or _CODE_BLOCK_RE.search(txt) or _FORM_JUNK_RE.search(txt):
        return False
    # Reject lines with too much punctuation/symbol density
    punct_cnt = sum(1 for ch in txt if not ch.isalnum() and not ch.isspace())
    if len(txt) == 0 or (punct_cnt / len(txt)) > 0.12:
        return False
    words = re.findall(r"[A-Za-z]+", txt)
    if len(words) < 6 or len(txt) < 35:
        return False
    # Reject OCR-glued mega-words or mostly 1-2 letter fragments
    if any(len(w) >= 17 for w in words):
        return False
    good_words = [w for w in words if 3 <= len(w) <= 14]
    if (len(good_words) / len(words)) < 0.60:
        return False
    return True


def _is_valid_topic_heading(title: str) -> bool:
    clean = _sanitize_text_line(title)
    if not clean or _BAD_HEADING_RE.match(clean.lower()) or _CODE_BLOCK_RE.search(clean):
        return False
    words = [w for w in re.findall(r"[A-Za-z0-9]+", clean) if len(w) >= 2]
    if not words or len(clean) < 3:
        return False
    alpha_words = [w for w in words if w.isalpha() and len(w) >= 3]
    return len(alpha_words) >= 1

def _tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z]{2,}", text.lower())
    return [w for w in words if w not in _STOPWORDS]



_FORM_OR_NOISE_HEADING_RE = re.compile(
    r"(?:\b(?:name of|title of|theme|sub\s*theme|proforma|example\s+1|class|mobile|email|address|block letters|strike off|enclose|signature|sign)\b|[:_]|\.{2,}|\s{3,})",
    re.I,
)


def _is_clean_section_heading(title: str) -> bool:
    clean = _sanitize_text_line(title)
    if not clean or not _is_valid_topic_heading(clean):
        return False
    if _FORM_OR_NOISE_HEADING_RE.search(clean):
        return False
    words = clean.split()
    if len(words) < 2 or len(words) > 8:
        return False
    if any(len(w) >= 15 for w in words):
        return False
    alpha_words = [w for w in words if w.isalpha() and len(w) >= 3]
    return len(alpha_words) >= 2

def _is_heading_line(line: str) -> str | None:
    s = line.strip()
    if len(s) < 3 or len(s) > 85:
        _cand = None
        return _cand if (_cand and _is_clean_section_heading(_cand)) else None
    if s.endswith((".", ";", ",")):
        _cand = None
        return _cand if (_cand and _is_clean_section_heading(_cand)) else None
    m = _HEADING_RE.match(s)
    if not m:
        _cand = None
        return _cand if (_cand and _is_clean_section_heading(_cand)) else None
    if m.group(1) and m.group(2):
        _cand = f"{m.group(1)} {m.group(2).strip().title()}"
        return _cand if (_cand and _is_clean_section_heading(_cand)) else None
    if m.group(3):
        letters = [c for c in m.group(3) if c.isalpha()]
        if letters and sum(1 for c in letters if c.isupper()) / len(letters) >= 0.75:
            _cand = m.group(3).strip().title()
            return _cand if (_cand and _is_clean_section_heading(_cand)) else None
    _cand = None
    return _cand if (_cand and _is_clean_section_heading(_cand)) else None


def segment_pages_into_topics(pages: list[tuple[int, str]], fallback_window: int = 3) -> list[dict]:
    """
    pages: list of (page_num, content) ordered by page_num.
    Returns list of dicts: {"title": str, "start_page": int, "end_page": int, "items": [(page_num, text), ...]}
    """
    topics: list[dict] = []
    current_topic: dict | None = None

    def _start_topic(title: str, page_num: int) -> dict:
        return {
            "title": title,
            "start_page": page_num,
            "end_page": page_num,
            "items": [],
        }

    for raw_pg, raw_text in pages:
        pg = max(1, int(raw_pg or 1))
        cleaned = clean_page_text(raw_text or "")
        if not cleaned:
            continue

        lines = [ln.strip() for ln in cleaned.split("\n") if ln.strip()]
        buf: list[str] = []

        for ln in lines:
            heading = _is_heading_line(ln)
            if heading:
                if buf:
                    if current_topic is None:
                        current_topic = _start_topic(f"Section (p.{pg})", pg)
                    current_topic["items"].append((pg, " ".join(buf)))
                    current_topic["end_page"] = max(current_topic["end_page"], pg)
                    buf = []
                if current_topic is not None and current_topic["items"]:
                    topics.append(current_topic)
                current_topic = _start_topic(heading, pg)
            else:
                buf.append(ln)

        if buf:
            if current_topic is None:
                current_topic = _start_topic(f"Pages {pg}–{min(pg + fallback_window - 1, pages[-1][0])}", pg)
            current_topic["items"].append((pg, " ".join(buf)))
            current_topic["end_page"] = max(current_topic["end_page"], pg)

        # If no headings exist at all, split into fixed page windows
        if current_topic and not any(_is_heading_line(x) for x in lines):
            window_span = (current_topic["end_page"] - current_topic["start_page"] + 1)
            if window_span >= fallback_window and pg < pages[-1][0]:
                topics.append(current_topic)
                current_topic = None

    if current_topic and current_topic["items"]:
        topics.append(current_topic)

    return topics

_BOILERPLATE_RE = re.compile(
    r"\b(?:reprint\s+20\d{2}-\d{2}|table\s+\d+(?:\.\d+)?|fig(?:ure)?\.?\s*\d+(?:\.\d+)?|example\s+\d+(?:\.\d+)?|exercises?)\b",
    re.I,
)
_CAPTION_ONLY_RE = re.compile(r"^\d+(?:\.\d+)+\s*(?:\([a-z0-9]+\)[,\s]*)+.*(?:respectively|shown|above|below)\.?$", re.I)


def _is_garbled_math_line(s: str) -> bool:
    tokens = s.split()
    if len(tokens) < 6:
        return False
    single_chars = sum(1 for tok in tokens if len(tok) == 1 and tok.isalnum())
    digits = sum(1 for ch in s if ch.isdigit())
    # High ratio of isolated 1-char symbols or dense digits with almost no full words
    full_words = [tok for tok in tokens if re.fullmatch(r"[A-Za-z]{4,}", tok)]
    if (single_chars / len(tokens)) > 0.42 and len(full_words) < 4:
        return True
    if (digits / max(1, len(s))) > 0.24 and len(full_words) < 5:
        return True
    return False

_OCR_NOISE_RE = re.compile(r"(?:\|\s*){2,}|[-–—=]{3,}|[_\{\}\[\]~]{2,}")
_FORM_CHAIN_RE = re.compile(r"(?:\bname of the\b.*){2,}|\b(?:sign|signature|enclose|strike off)\b.*:", re.I)


def _is_readable_bullet(s: str) -> bool:
    if _OCR_NOISE_RE.search(s) or _FORM_CHAIN_RE.search(s):
        return False
    tokens = s.split()
    if len(tokens) < 5:
        return False
    if any(re.fullmatch(r"[A-Za-z]{18,}", tok) for tok in tokens):
        return False
    good_words = [tok for tok in tokens if re.fullmatch(r"[A-Za-z]{3,12}", tok)]
    return (len(good_words) / len(tokens)) >= 0.45


_CODE_OR_PIN_RE = re.compile(
    r"(?:#include|#define|void\s+setup|void\s+loop|digitalwrite|analogread|pinmode|lcd\d*|serial\.begin|gnd|vcc|pwm|trig|echo|baud)",
    re.I,
)
_JUNK_HEADING_RE = re.compile(
    r"^(?:ne\s+ae|en|input\)?\s*\d*|detailed\s+construction\s+and\s+explanation\s+of)$",
    re.I,
)


def _is_clean_summary_bullet(s: str) -> bool:
    txt = re.sub(r"\s+", " ", str(s or "")).strip()
    if not txt or _CODE_OR_PIN_RE.search(txt):
        return False
    # Drop lines with heavy symbol/pipe/punctuation clutter
    non_alnum = sum(1 for ch in txt if not ch.isalnum() and not ch.isspace())
    if len(txt) > 0 and (non_alnum / len(txt)) > 0.14:
        return False
    words = re.findall(r"[A-Za-z]{2,}", txt)
    if len(words) < 5:
        return False
    # Drop OCR-glued mega-tokens or tiny fragmented tokens
    if any(len(w) >= 17 for w in words):
        return False
    real_words = [w for w in words if 3 <= len(w) <= 13]
    return (len(real_words) / len(words)) >= 0.55


def summarize_topic(topic: dict, max_bullets: int = 5) -> dict:
    """
    Extracts key cited sentences/lines for a single topic dict.
    """
    candidates: list[tuple[int, str]] = []
    for pg, block in topic.get("items", []):
        for sent in _SENT_SPLIT_RE.split(block):
            s = re.sub(r"\s+", " ", sent).strip()
            word_count = len(re.findall(r"[A-Za-z]{3,}", s))
            if (
                25 <= len(s) <= 320
                and word_count >= 4
                and not _BOILERPLATE_RE.search(s)
                and not _CAPTION_ONLY_RE.match(s)
                and not _is_garbled_math_line(s)
                and _is_readable_bullet(_sanitize_text_line(s))
                and _is_clean_summary_bullet(_sanitize_text_line(s))
                and _is_valid_summary_bullet(s)
                and _is_readable_bullet(s) and _is_clean_summary_bullet(s)
            ):
                candidates.append((pg, s))

    if not candidates:
        candidates = [(topic.get("start_page", 1), re.sub(r"\s+", " ", blk).strip()[:280]) for pg, blk in topic.get("items", [])[:max_bullets]]

    doc_tokens = [_tokenize(s) for _, s in candidates]
    df: Counter[str] = Counter()
    for toks in doc_tokens:
        df.update(set(toks))

    n_docs = max(1, len(candidates))
    scored: list[tuple[float, int, int, str]] = []

    for idx, ((pg, sent), toks) in enumerate(zip(candidates, doc_tokens)):
        if not toks:
            continue
        tf = Counter(toks)
        score = sum(
            (cnt / len(toks)) * (1.0 + math.log((1 + n_docs) / (1 + df[tok])))
            for tok, cnt in tf.items()
        )
        # Position bias: earlier sentences in a section often introduce core concepts
        score += max(0.0, 0.35 - idx * 0.03)
        if _DEF_CUE_RE.search(sent):
            score += 0.45
        if _MATH_CUE_RE.search(sent):
            score += 0.35
        scored.append((score, idx, pg, sent))

    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = sorted(scored[:max_bullets], key=lambda x: x[1])

    bullets = [f"{sent} [p. {pg}]" for _, _, pg, sent in picked]
    return {
        "title": topic["title"],
        "start_page": topic.get("start_page", 1),
        "end_page": topic.get("end_page", 1),
        "bullets": bullets,
    }


def generate_and_store_summaries(db_path: Path, pdf_filename: str, max_bullets: int = 5) -> list[dict]:
    db_file = Path(db_path).resolve()
    conn = init_db(db_file)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS topic_summaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pdf_filename TEXT NOT NULL,
            topic_title TEXT NOT NULL,
            start_page INTEGER NOT NULL,
            end_page INTEGER NOT NULL,
            bullets_json TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    rows = conn.execute(
        "SELECT page_num, content FROM pages WHERE pdf_filename = ? ORDER BY CAST(page_num AS INTEGER) ASC",
        (pdf_filename,),
    ).fetchall()

    topics = segment_pages_into_topics([(int(p or 1), c or "") for p, c in rows])
    summaries = [summarize_topic(t, max_bullets=max_bullets) for t in topics]

    with conn:
        conn.execute("DELETE FROM topic_summaries WHERE pdf_filename = ?", (pdf_filename,))
        conn.executemany(
            """
            INSERT INTO topic_summaries (pdf_filename, topic_title, start_page, end_page, bullets_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (
                    pdf_filename,
                    s["title"],
                    s["start_page"],
                    s["end_page"],
                    json.dumps(s["bullets"], ensure_ascii=False),
                )
                for s in summaries
            ],
        )

    conn.close()
    return summaries
