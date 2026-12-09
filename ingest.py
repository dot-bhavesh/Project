from pathlib import Path
import sqlite3
import pymupdf

from db import init_db, sha256_file
from text_cleaner import clean_page_text


def _resolve_input_pdf(pdf_path: Path, base_dir: Path) -> Path:
    if pdf_path.is_file():
        return pdf_path.resolve()
    cand = (base_dir / pdf_path).resolve()
    if cand.is_file():
        return cand
    return pdf_path.resolve()


def extract_page_with_fallback(
    page: pymupdf.Page,
    min_chars: int = 40,
    ocr_lang: str = "eng",
) -> tuple[str, bool]:
    native_text = clean_page_text(page.get_text("text"))
    non_ws = len("".join(native_text.split()))
    if non_ws >= min_chars:
        return native_text, False

    textpage = page.get_textpage_ocr(language=ocr_lang, dpi=200, full=True)
    ocr_text = clean_page_text(page.get_text("text", textpage=textpage))
    return ocr_text, True


def _pages_has_book_col(conn: sqlite3.Connection) -> bool:
    cols = [r[1].lower() for r in conn.execute("PRAGMA table_info(pages)").fetchall()]
    return "book_name" in cols


def ingest_pdf(
    pdf_path: Path,
    db_path: Path,
    subject: str,
    book_name: str,
    min_chars: int = 40,
    ocr_lang: str = "eng",
) -> dict:
    project_dir = Path(__file__).resolve().parent
    resolved_pdf = _resolve_input_pdf(Path(pdf_path), project_dir)
    if not resolved_pdf.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    resolved_db = Path(db_path).resolve()
    file_hash = sha256_file(resolved_pdf)
    conn = init_db(resolved_db)

    existing = conn.execute(
        "SELECT filename, page_count, ocr_pages FROM documents WHERE file_hash = ?",
        (file_hash,),
    ).fetchone()
    if existing:
        conn.close()
        return {
            "skipped": True,
            "filename": existing[0],
            "page_count": existing[1],
            "ocr_pages": existing[2],
        }

    doc = pymupdf.open(resolved_pdf)
    ocr_count = 0
    rows_to_insert = []
    has_book = _pages_has_book_col(conn)

    for idx in range(len(doc)):
        page = doc[idx]
        text, used_ocr = extract_page_with_fallback(page, min_chars=min_chars, ocr_lang=ocr_lang)
        if used_ocr:
            ocr_count += 1
        if has_book:
            rows_to_insert.append((subject, book_name, resolved_pdf.name, idx + 1, text))
        else:
            rows_to_insert.append((subject, resolved_pdf.name, idx + 1, text))

    doc.close()

    insert_sql = (
        "INSERT INTO pages (subject, book_name, pdf_filename, page_num, content) VALUES (?, ?, ?, ?, ?)"
        if has_book
        else "INSERT INTO pages (subject, pdf_filename, page_num, content) VALUES (?, ?, ?, ?)"
    )

    with conn:
        conn.executemany(insert_sql, rows_to_insert)
        conn.execute(
            """
            INSERT INTO documents (file_hash, filename, subject, book_name, page_count, ocr_pages, status)
            VALUES (?, ?, ?, ?, ?, ?, 'indexed')
            """,
            (file_hash, resolved_pdf.name, subject, book_name, len(rows_to_insert), ocr_count),
        )

    conn.close()
    return {
        "skipped": False,
        "filename": resolved_pdf.name,
        "page_count": len(rows_to_insert),
        "ocr_pages": ocr_count,
    }


def _save_pdf_source_record(pdf_path: Path, db_path: Path | None = None) -> None:
    import json
    try:
        p = Path(pdf_path).resolve()
        if not p.exists():
            return
        roots = [Path(__file__).resolve().parent, Path.cwd()]
        if db_path:
            roots.insert(0, Path(db_path).resolve().parent)
        map_file = roots[0] / ".pdf_source_map.json"
        data = {}
        if map_file.exists():
            loaded = json.loads(map_file.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(loaded, dict):
                data = loaded
        data[p.name] = str(p)
        map_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass

