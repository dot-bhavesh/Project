from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from typing import Any

DEFAULT_DB_PATH = "ncert.db"
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_]+")
_SEARCH_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")

_SEARCH_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "into", "is", "it", "of", "on", "or", "that", "the",
    "this", "to", "what", "when", "where", "which", "with", "find",
    "show", "explain", "define", "derive", "give", "tell", "me",
}

_SEARCH_TYPO_MAP = {
    "dimention": "dimension",
    "dimentions": "dimensions",
    "dimenson": "dimension",
    "veloctiy": "velocity",
    "velocitiy": "velocity",
    "aceleration": "acceleration",
    "accelaration": "acceleration",
    "formla": "formula",
    "formular": "formula",
    "eqaution": "equation",
    "equaton": "equation",
    "projecitle": "projectile",
    "projectle": "projectile",
    "momenutm": "momentum",
    "momemtum": "momentum",
    "thermdynamics": "thermodynamics",
    "gravitaion": "gravitation",
    "oscilations": "oscillations",
    "chemisty": "chemistry",
    "phyics": "physics",
    "equilibirum": "equilibrium",
    "equilibruim": "equilibrium",
}


def normalize_typos(query: str) -> str:
    if not query:
        return ""
    fixed = [
        _SEARCH_TYPO_MAP.get(tok.lower(), tok.lower())
        for tok in _SEARCH_TOKEN_RE.findall(query)
    ]
    return " ".join(fixed)


def _extract_meaningful_tokens(query: str) -> list[str]:
    norm = normalize_typos(query)
    if not norm:
        return []
    toks = _SEARCH_TOKEN_RE.findall(norm)
    filtered = [t for t in toks if len(t) > 1 and t.lower() not in _SEARCH_STOPWORDS]
    return list(dict.fromkeys(filtered if filtered else toks))


def _sanitize_fts_query(query: str) -> str:
    """
    Convert user input into a safe FTS5 MATCH expression using meaningful
    tokens joined with OR so broad/question queries aren't over-filtered by stopwords.
    """
    tokens = _extract_meaningful_tokens(query)
    if not tokens:
        fallback = _TOKEN_PATTERN.findall(query or "")
        tokens = list(dict.fromkeys(fallback))
    if not tokens:
        return ""
    return " OR ".join(f'"{token}"' for token in tokens)


def search_ncert(
    query: str,
    subject: str | None = None,
    limit: int = 5,
    db_path: str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """
    Search NCERT pages offline using SQLite FTS5 and BM25 ranking.
    """
    if limit <= 0:
        return []

    fts_query = _sanitize_fts_query(query)
    if not fts_query:
        return []

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"SQLite database not found at: {db_path}")

    sql = """
        SELECT
            subject,
            book_name,
            pdf_filename,
            page_num,
            snippet(pages, 4, '[', ']', '...', 18) AS snippet,
            content AS full_content
        FROM pages
        WHERE pages MATCH ?
    """
    params: list[Any] = [fts_query]

    if subject is not None and subject.strip() and subject.strip().lower() != "all":
        sql += " AND subject = ? COLLATE NOCASE"
        params.append(subject.strip())

    sql += " ORDER BY bm25(pages) ASC LIMIT ?"
    params.append(max(limit * 3, limit))

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    return [
        {
            "subject": row["subject"],
            "book_name": row["book_name"],
            "pdf_filename": row["pdf_filename"],
            "page_num": row["page_num"],
            "snippet": row["snippet"],
            "full_content": row["full_content"],
        }
        for row in rows[:limit]
    ]


def _create_dummy_ncert_db(db_path: str) -> None:
    sample_pages = [
        (
            "Chemistry",
            "Chemistry Part I",
            "kech106.pdf",
            1,
            "Equilibrium in physical and chemical processes: Chemical equilibrium is the state "
            "in which the rates of forward and reverse reactions are equal and concentrations remain constant.",
        ),
        (
            "Physics",
            "Physics Part I",
            "keph103.pdf",
            52,
            "Kinematic equations for uniformly accelerated motion along a straight line: "
            "v = u + at, s = ut + 1/2*a*t^2, and v^2 - u^2 = 2as.",
        ),
    ]
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("DROP TABLE IF EXISTS pages")
        conn.execute(
            """
            CREATE VIRTUAL TABLE pages USING fts5(
                subject,
                book_name,
                pdf_filename,
                page_num UNINDEXED,
                content
            )
            """
        )
        conn.executemany(
            "INSERT INTO pages (subject, book_name, pdf_filename, page_num, content) VALUES (?, ?, ?, ?, ?)",
            sample_pages,
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    fd, temp_db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        _create_dummy_ncert_db(temp_db_path)
        res = search_ncert("what is equilibrium", db_path=temp_db_path)
        assert len(res) >= 1 and "equilibrium" in res[0]["full_content"].lower()
        assert search_ncert("??? +++ --- ===", db_path=temp_db_path) == []
        print("search_engine.py smoke test passed.")
    finally:
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)
