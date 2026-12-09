from __future__ import annotations

import argparse
import json
import logging
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Iterable

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("indexer")

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_BOOKS_DIR = PROJECT_ROOT / "ncert_books"
DEFAULT_DB_PATH = PROJECT_ROOT / "ncert.db"
SOURCE_MAP_FILENAME = ".pdf_source_map.json"

DIR_META: dict[str, tuple[str, str]] = {
    "physics_i": ("Physics", "Physics Part I"),
    "physics_1": ("Physics", "Physics Part I"),
    "physics_ii": ("Physics", "Physics Part II"),
    "physics_2": ("Physics", "Physics Part II"),
    "chemistry_i": ("Chemistry", "Chemistry Part I"),
    "chemistry_1": ("Chemistry", "Chemistry Part I"),
    "chemistry_ii": ("Chemistry", "Chemistry Part II"),
    "chemistry_2": ("Chemistry", "Chemistry Part II"),
    "mathematics": ("Maths", "Mathematics NCERT Class 11"),
    "maths": ("Maths", "Mathematics NCERT Class 11"),
}

PREFIX_META: dict[str, tuple[str, str]] = {
    "keph1": ("Physics", "Physics Part I"),
    "keph2": ("Physics", "Physics Part II"),
    "kech1": ("Chemistry", "Chemistry Part I"),
    "kech2": ("Chemistry", "Chemistry Part II"),
    "kemh1": ("Maths", "Mathematics NCERT Class 11"),
}

# Matches standalone page numbers or "Page X" / "X" lines
_STANDALONE_NUM_RE = re.compile(r"^\s*(?:page\s*)?\d{1,4}\s*$", re.IGNORECASE)
_MULTI_SPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\s*\n\s*([A-Za-z])")
_ALNUM_RE = re.compile(r"[A-Za-z0-9]")


def _import_pdf_reader():
    """Import PdfReader from pypdf with a helpful installation message."""
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
        return PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'pypdf'. Install it in your terminal with: pip install pypdf"
        ) from exc


def infer_subject_and_book(pdf_path: Path, books_dir: Path = DEFAULT_BOOKS_DIR) -> tuple[str, str]:
    """Infer (subject, book_name) from parent folder name or NCERT filename prefix."""
    resolved_pdf = pdf_path.resolve()
    resolved_books = books_dir.resolve()

    try:
        rel_parts = resolved_pdf.relative_to(resolved_books).parts
        for part in reversed(rel_parts[:-1]):
            key = part.strip().lower().replace(" ", "_")
            if key in DIR_META:
                return DIR_META[key]
    except ValueError:
        pass

    stem_lower = resolved_pdf.stem.lower()
    for prefix, meta in PREFIX_META.items():
        if stem_lower.startswith(prefix):
            return meta

    return ("General", resolved_pdf.stem)


def iter_pdf_files(books_dir: Path = DEFAULT_BOOKS_DIR) -> list[Path]:
    """Find all .pdf files under books_dir sorted deterministically."""
    if not books_dir.is_dir():
        return []
    return sorted(
        (
            p.resolve()
            for p in books_dir.rglob("*")
            if p.is_file() and p.suffix.lower() == ".pdf"
        ),
        key=lambda p: str(p).lower(),
    )


def clean_page_text(raw_text: str) -> str:
    """
    Normalize extracted PDF text while preserving line/paragraph structure
    and removing standalone page number lines.
    """
    if not raw_text:
        return ""

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    # Rejoin hyphenated words broken across line wraps (e.g., "electro-\nstatic" -> "electrostatic")
    text = _HYPHEN_BREAK_RE.sub(r"\1\2", text)

    cleaned_lines: list[str] = []
    for line in text.split("\n"):
        line = _MULTI_SPACE_RE.sub(" ", line).strip()
        if not line:
            cleaned_lines.append("")
            continue
        if _STANDALONE_NUM_RE.match(line):
            continue
        cleaned_lines.append(line)

    joined = "\n".join(cleaned_lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined).strip()

    # Skip pages that contain only symbols/punctuation with no letters or digits
    if not _ALNUM_RE.search(joined):
        return ""
    return joined


def extract_pdf_pages(
    pdf_path: Path,
    books_dir: Path = DEFAULT_BOOKS_DIR,
) -> list[tuple[str, str, str, int, str]]:
    """
    Extract cleaned text from each page of a PDF.

    Returns rows matching `pages(subject, book_name, pdf_filename, page_num, content)`.
    """
    PdfReader = _import_pdf_reader()
    resolved_pdf = pdf_path.resolve()
    subject, book_name = infer_subject_and_book(resolved_pdf, books_dir=books_dir)
    rows: list[tuple[str, str, str, int, str]] = []

    try:
        reader = PdfReader(str(resolved_pdf))
    except Exception as exc:
        logger.warning("Skipping unreadable PDF '%s': %s", resolved_pdf.name, exc)
        return rows

    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception as exc:
            logger.warning("Skipping encrypted PDF '%s': %s", resolved_pdf.name, exc)
            return rows

    total_pages = len(reader.pages)
    for idx in range(total_pages):
        page_num = idx + 1
        try:
            raw_text = reader.pages[idx].extract_text() or ""
        except Exception as exc:
            logger.warning(
                "Failed to extract page %d of '%s': %s",
                page_num,
                resolved_pdf.name,
                exc,
            )
            continue

        cleaned = clean_page_text(raw_text)
        if cleaned:
            rows.append((subject, book_name, resolved_pdf.name, page_num, cleaned))

    return rows


def save_pdf_source_record(pdf_path: Path, db_path: Path) -> None:
    """Persist a mapping from PDF filename to its resolved source path alongside the DB."""
    try:
        resolved_pdf = pdf_path.resolve()
        if not resolved_pdf.exists():
            return
        map_file = db_path.resolve().parent / SOURCE_MAP_FILENAME
        data: dict[str, str] = {}
        if map_file.exists():
            loaded = json.loads(map_file.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(loaded, dict):
                data = {str(k): str(v) for k, v in loaded.items()}
        data[resolved_pdf.name] = str(resolved_pdf)
        map_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as exc:
        logger.debug("Could not write source map for '%s': %s", pdf_path.name, exc)


def init_fts_db(db_path: Path = DEFAULT_DB_PATH, rebuild: bool = False) -> sqlite3.Connection:
    """Create SQLite connection and ensure the FTS5 `pages` virtual table exists."""
    resolved_db = db_path.resolve()
    resolved_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved_db))
    conn.execute("PRAGMA temp_store = MEMORY;")

    if rebuild:
        conn.execute("DROP TABLE IF EXISTS pages")

    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(
            subject,
            book_name,
            pdf_filename,
            page_num UNINDEXED,
            content,
            tokenize = 'unicode61 remove_diacritics 2'
        )
        """
    )
    conn.commit()
    return conn


def build_index(
    books_dir: Path = DEFAULT_BOOKS_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    rebuild: bool = True,
) -> dict[str, int]:
    """
    Index all PDFs under `books_dir` into SQLite FTS5 at `db_path`.

    Returns summary counts: pdfs_processed, pages_indexed, elapsed_ms.
    """
    start = time.perf_counter()
    resolved_books = books_dir.resolve()
    resolved_db = db_path.resolve()
    pdf_files = iter_pdf_files(books_dir=resolved_books)

    conn = init_fts_db(db_path=resolved_db, rebuild=rebuild)
    if not pdf_files:
        logger.warning("No PDF files found in '%s'.", resolved_books)
        conn.close()
        return {
            "pdfs_processed": 0,
            "pages_indexed": 0,
            "elapsed_ms": int((time.perf_counter() - start) * 1000),
        }

    total_pages_indexed = 0
    pdfs_processed = 0

    try:
        conn.execute("BEGIN")
        for pdf_path in pdf_files:
            save_pdf_source_record(pdf_path, resolved_db)
            page_rows = extract_pdf_pages(pdf_path, books_dir=resolved_books)
            if not page_rows:
                logger.info("No extractable text found in '%s'.", pdf_path.name)
                pdfs_processed += 1
                continue

            if not rebuild:
                conn.execute("DELETE FROM pages WHERE pdf_filename = ?", (pdf_path.name,))

            conn.executemany(
                """
                INSERT INTO pages (subject, book_name, pdf_filename, page_num, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                page_rows,
            )
            total_pages_indexed += len(page_rows)
            pdfs_processed += 1
            logger.info("Indexed '%s' (%d pages).", pdf_path.name, len(page_rows))

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return {
        "pdfs_processed": pdfs_processed,
        "pages_indexed": total_pages_indexed,
        "elapsed_ms": elapsed_ms,
    }


def _parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Index Class 11 NCERT PDFs into an offline SQLite FTS5 database."
    )
    parser.add_argument(
        "--books-dir",
        type=Path,
        default=DEFAULT_BOOKS_DIR,
        help=f"Directory containing NCERT PDFs (default: {DEFAULT_BOOKS_DIR})",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"Output SQLite database path (default: {DEFAULT_DB_PATH})",
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="Update/append per PDF instead of dropping and rebuilding the `pages` table.",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


if __name__ == "__main__":
    args = _parse_args()
    try:
        stats = build_index(
            books_dir=args.books_dir,
            db_path=args.db_path,
            rebuild=not args.append,
        )
        print(
            f"Done: {stats['pdfs_processed']} PDF(s), {stats['pages_indexed']} page(s) "
            f"indexed in {stats['elapsed_ms']} ms -> {args.db_path}"
        )
    except (RuntimeError, sqlite3.Error, OSError) as exc:
        logger.error("Indexing failed: %s", exc)
        sys.exit(1)
