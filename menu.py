from __future__ import annotations

import re
import select
import sqlite3
import subprocess
import sys
import termios
import tty
from pathlib import Path

from search_engine import DEFAULT_DB_PATH

_PUA_RE = re.compile(r"[\uE000-\uF8FF\U000F0000-\U000FFFFD\U00100000-\U0010FFFD]")
_WORD_MAP = {
    "ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "FIVE": "5",
    "SIX": "6", "SEVEN": "7", "EIGHT": "8", "NINE": "9", "TEN": "10",
}
_KNOWN_TITLES = {
    "keph101": "Ch 1: Units and Measurements",
    "keph102": "Ch 2: Motion in a Straight Line",
    "keph103": "Ch 3: Motion in a Plane",
    "keph104": "Ch 4: Laws of Motion",
    "keph105": "Ch 5: Work, Energy and Power",
    "keph106": "Ch 6: System of Particles and Rotational Motion",
    "keph107": "Ch 7: Gravitation",
    "keph201": "Ch 8: Mechanical Properties of Solids",
    "keph202": "Ch 9: Mechanical Properties of Fluids",
    "keph203": "Ch 10: Thermal Properties of Matter",
    "keph204": "Ch 11: Thermodynamics",
    "keph205": "Ch 12: Kinetic Theory",
    "keph206": "Ch 13: Oscillations",
    "keph207": "Ch 14: Waves",
    "keph1a1": "Appendix / Answers (Part I)",
    "keph1an": "Answers / Notes (Part I)",
    "keph1ps": "Problem Supplement (Part I)",
    "keph2a1": "Appendix / Answers (Part II)",
    "keph2an": "Answers / Notes (Part II)",
    "keph2ps": "Problem Supplement (Part II)",
    "leph101": "Ch 1: Electric Charges and Fields",
    "leph102": "Ch 2: Electrostatic Potential and Capacitance",
    "leph103": "Ch 3: Current Electricity",
    "leph104": "Ch 4: Moving Charges and Magnetism",
    "leph105": "Ch 5: Magnetism and Matter",
    "leph106": "Ch 6: Electromagnetic Induction",
    "leph107": "Ch 7: Alternating Current",
    "leph108": "Ch 8: Electromagnetic Waves",
    "leph201": "Ch 9: Ray Optics and Optical Instruments",
    "leph202": "Ch 10: Wave Optics",
    "leph203": "Ch 11: Dual Nature of Radiation and Matter",
    "leph204": "Ch 12: Atoms",
    "leph205": "Ch 13: Nuclei",
    "leph206": "Ch 14: Semiconductor Electronics",
    "leph1a1": "Appendix / Answers (Part I)",
    "leph1an": "Answers / Notes (Part I)",
    "leph1ps": "Problem Supplement (Part I)",
    "leph2a1": "Appendix / Answers (Part II)",
    "leph2an": "Answers / Notes (Part II)",
    "leph2ps": "Problem Supplement (Part II)",
    "kech101": "Ch 1: Some Basic Concepts of Chemistry",
    "kech102": "Ch 2: Structure of Atom",
    "kech103": "Ch 3: Classification of Elements and Periodicity in Properties",
    "kech104": "Ch 4: Chemical Bonding and Molecular Structure",
    "kech105": "Ch 5: Chemical Thermodynamics",
    "kech106": "Ch 6: Equilibrium",
    "kech201": "Ch 7: Redox Reactions",
    "kech202": "Ch 8: Organic Chemistry — Some Basic Principles and Techniques",
    "kech203": "Ch 9: Hydrocarbons",
    "kech1a1": "Appendix / Answers (Part I)",
    "kech1an": "Answers / Notes (Part I)",
    "kech1ps": "Problem Supplement (Part I)",
    "kech2a1": "Appendix / Answers (Part II)",
    "kech2an": "Answers / Notes (Part II)",
    "kech2ps": "Problem Supplement (Part II)",
    "lech101": "Ch 1: Solutions",
    "lech102": "Ch 2: Electrochemistry",
    "lech103": "Ch 3: Chemical Kinetics",
    "lech104": "Ch 4: The d- and f-Block Elements",
    "lech105": "Ch 5: Coordination Compounds",
    "lech201": "Ch 6: Haloalkanes and Haloarenes",
    "lech202": "Ch 7: Alcohols, Phenols and Ethers",
    "lech203": "Ch 8: Aldehydes, Ketones and Carboxylic Acids",
    "lech204": "Ch 9: Amines",
    "lech205": "Ch 10: Biomolecules",
    "lech1a1": "Appendix / Answers (Part I)",
    "lech1an": "Answers / Notes (Part I)",
    "lech1ps": "Problem Supplement (Part I)",
    "lech2a1": "Appendix / Answers (Part II)",
    "lech2an": "Answers / Notes (Part II)",
    "lech2ps": "Problem Supplement (Part II)",
    "kemh101": "Ch 1: Sets",
    "kemh102": "Ch 2: Relations and Functions",
    "kemh103": "Ch 3: Trigonometric Functions",
    "kemh104": "Ch 4: Complex Numbers and Quadratic Equations",
    "kemh105": "Ch 5: Linear Inequalities",
    "kemh106": "Ch 6: Permutations and Combinations",
    "kemh107": "Ch 7: Binomial Theorem",
    "kemh108": "Ch 8: Sequences and Series",
    "kemh109": "Ch 9: Straight Lines",
    "kemh110": "Ch 10: Conic Sections",
    "kemh111": "Ch 11: Introduction to Three Dimensional Geometry",
    "kemh112": "Ch 12: Limits and Derivatives",
    "kemh113": "Ch 13: Statistics",
    "kemh114": "Ch 14: Probability",
    "kemh1a1": "Appendix / Answers (Part I)",
    "kemh1an": "Answers / Notes (Part I)",
    "kemh1ps": "Problem Supplement (Part I)",
    "kemh2a1": "Appendix / Answers (Part II)",
    "kemh2an": "Answers / Notes (Part II)",
    "kemh2ps": "Problem Supplement (Part II)",
    "lemh101": "Ch 1: Relations and Functions",
    "lemh102": "Ch 2: Inverse Trigonometric Functions",
    "lemh103": "Ch 3: Matrices",
    "lemh104": "Ch 4: Determinants",
    "lemh105": "Ch 5: Continuity and Differentiability",
    "lemh106": "Ch 6: Applications of Derivatives",
    "lemh201": "Ch 7: Integrals",
    "lemh202": "Ch 8: Applications of Integrals",
    "lemh203": "Ch 9: Differential Equations",
    "lemh204": "Ch 10: Vector Algebra",
    "lemh205": "Ch 11: Three Dimensional Geometry",
    "lemh206": "Ch 12: Linear Programming",
    "lemh207": "Ch 13: Probability",
    "lemh1a1": "Appendix / Answers (Part I)",
    "lemh1an": "Answers / Notes (Part I)",
    "lemh1ps": "Problem Supplement (Part I)",
    "lemh2a1": "Appendix / Answers (Part II)",
    "lemh2an": "Answers / Notes (Part II)",
    "lemh2ps": "Problem Supplement (Part II)",
}

BANNER = [
    ' ██████╗ ██╗   ██╗ █████╗ ███╗   ██╗    ██╗   ██╗ █████╗ ███╗   ██╗████████╗██████╗  █████╗ ',
    '██╔════╝ ╚██╗ ██╔╝██╔══██╗████╗  ██║    ╚██╗ ██╔╝██╔══██╗████╗  ██║╚══██╔══╝██╔══██╗██╔══██╗',
    '██║  ███╗ ╚████╔╝ ███████║██╔██╗ ██║     ╚████╔╝ ███████║██╔██╗ ██║   ██║   ██████╔╝███████║',
    '██║   ██║  ╚██╔╝  ██╔══██║██║╚██╗██║      ╚██╔╝  ██╔══██║██║╚██╗██║   ██║   ██╔══██╗██╔══██║',
    '╚██████╔╝   ██║   ██║  ██║██║ ╚████║       ██║   ██║  ██║██║ ╚████║   ██║   ██║  ██║██║  ██║',
    ' ╚═════╝    ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═══╝       ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═══╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝',
]


def _palette() -> dict[str, str]:
    return {
        "banner": "\x1b[1;36m",
        "title": "\x1b[1;35m",
        "sub": "\x1b[2;37m",
        "rule": "\x1b[90m",
        "active": "\x1b[1;32m",
        "item": "\x1b[37m",
        "search": "\x1b[1;33m",
        "hint": "\x1b[2m",
        "rst": "\x1b[0m",
    }


def _read_key() -> str:
    tty_in = None
    try:
        if sys.stdin.isatty():
            stream = sys.stdin
        else:
            tty_in = open("/dev/tty", "r", encoding="utf-8", errors="ignore")
            stream = tty_in
        fd = stream.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = stream.read(1)
            if not ch:
                return "q"
            if ch == "\x03":
                return "q"
            if ch in ("\r", "\n"):
                return "ENTER"
            if ch in ("\x7f", "\x08"):
                return "BACKSPACE"
            if ch == "\x1b":
                # Drain full escape sequence (e.g. \x1b[A, \x1bOA, \x1b[1;5A)
                seq = ""
                while select.select([stream], [], [], 0.08)[0]:
                    nxt = stream.read(1)
                    if not nxt:
                        break
                    seq += nxt
                    if len(seq) >= 2 and (nxt.isalpha() or nxt == "~"):
                        break
                if seq.endswith("A"):
                    return "UP"
                if seq.endswith("B"):
                    return "DOWN"
                if seq.endswith("C"):
                    return "RIGHT"
                if seq.endswith("D"):
                    return "LEFT"
                # Avoid accidental exit on stray terminal escape sequences
                return "IGNORE"
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    except (OSError, termios.error):
        line = sys.stdin.readline()
        if not line:
            return "q"
        stripped = line.strip()
        if stripped == "":
            return "ENTER"
        return stripped[0]
    finally:
        if tty_in is not None:
            tty_in.close()

def _normalize_subject_name(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip().replace("_", " ")
    # Strip trailing part numbers like "Physics I", "Chemistry II", "Part 1"
    s = re.sub(r"\s+(?:part\s*)?(?:i{1,3}|iv|1|2)$", "", s, flags=re.IGNORECASE).strip()
    low = s.lower()
    if low.startswith("phys"):
        return "Physics"
    if low.startswith("chem"):
        return "Chemistry"
    if low.startswith("math"):
        return "Mathematics"
    if low.startswith("bio"):
        return "Biology"
    return s.title()


def _list_subjects(db_path: Path) -> list[str]:
    db_path = Path(db_path)
    found: list[str] = []
    seen: set[str] = set()

    def _add(val: str | None) -> None:
        cleaned = _normalize_subject_name(val)
        if not cleaned or cleaned.lower() == "all":
            return
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            found.append(cleaned)

    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        try:
            for tbl in ("pages", "chunks"):
                try:
                    rows = conn.execute(
                        f"SELECT DISTINCT subject FROM {tbl} WHERE subject IS NOT NULL AND TRIM(subject) != '' ORDER BY subject"
                    ).fetchall()
                    for (subj,) in rows:
                        _add(subj)
                except sqlite3.Error:
                    continue
        finally:
            conn.close()

    project_dir = Path(__file__).resolve().parent
    for books_dir in (project_dir / "ncert_books", project_dir / "books", project_dir / "pdfs"):
        if books_dir.is_dir():
            for child in sorted(books_dir.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    _add(child.name)

    order = {"physics": 0, "chemistry": 1, "mathematics": 2, "biology": 3}
    found.sort(key=lambda x: (order.get(x.lower(), 99), x.lower()))
    return found

def _subject_matches(val: str | None, target: str) -> bool:
    if not target or target.strip().lower() == "all":
        return True
    t = target.strip().lower()
    v = (val or "").strip().lower().replace("_", " ")
    if not v:
        return False
    if v == t or v.startswith(t + " ") or t.startswith(v + " "):
        return True
    aliases = {
        "physics": ("phys", "keph"),
        "chemistry": ("chem", "kech"),
        "mathematics": ("math", "kemh"),
        "biology": ("bio", "kebo"),
    }
    for key, prefixes in aliases.items():
        if t == key or t.startswith(key):
            return any(v.startswith(p) for p in prefixes) or key in v
    return t in v


def _list_chapters(db_path: Path, subject: str | None) -> list[tuple[str, int]]:
    db_path = Path(db_path)
    target = (subject or "All").strip()
    results: list[tuple[str, int]] = []
    seen: set[str] = set()

    def _add_item(name: str | None, page: int = 1) -> None:
        if not name:
            return
        s = str(name).strip()
        if not s:
            return
        k = s.lower()
        if k not in seen:
            seen.add(k)
            results.append((s, max(1, int(page or 1))))

    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        try:
            for sql, use_subj in (
                (
                    "SELECT subject, pdf_filename, MIN(page_num) FROM pages WHERE pdf_filename IS NOT NULL AND TRIM(pdf_filename) != '' GROUP BY subject, pdf_filename ORDER BY MIN(page_num), pdf_filename",
                    True,
                ),
                (
                    "SELECT subject, chapter, MIN(page) FROM chunks WHERE chapter IS NOT NULL AND TRIM(chapter) != '' GROUP BY subject, chapter ORDER BY MIN(page), chapter",
                    True,
                ),
            ):
                try:
                    rows = conn.execute(sql).fetchall()
                    for r_subj, r_item, r_pg in rows:
                        if not use_subj or _subject_matches(r_subj, target):
                            _add_item(r_item, r_pg or 1)
                    if results:
                        return results
                except sqlite3.Error:
                    continue
        finally:
            conn.close()

    # Fallback: scan PDF files on disk if DB has no entries for this subject
    project_dir = Path(__file__).resolve().parent
    for books_dir in (project_dir / "ncert_books", project_dir / "books", project_dir / "pdfs"):
        if not books_dir.is_dir():
            continue
        for pdf_file in sorted(books_dir.rglob("*.pdf")):
            rel_path_str = str(pdf_file.relative_to(project_dir))
            parent_subj = pdf_file.parent.name if pdf_file.parent != books_dir else ""
            if _subject_matches(parent_subj, target) or _subject_matches(pdf_file.stem, target):
                _add_item(rel_path_str, 1)

    return results

def _local_clean_text(t: str) -> str:
    return " ".join(_PUA_RE.sub(" ", t or "").split())

def _clean_chapter_label(raw_name: str | None, page_num: int = 1) -> str:
    if not raw_name:
        return f"Untitled Section (p.{max(1, int(page_num or 1))})"
    text = str(raw_name).strip()
    stem = Path(text).stem.strip().lower()
    known = globals().get("_KNOWN_TITLES") or {}
    if stem in known:
        return known[stem]

    cleaned = re.sub(r"\.pdf$", "", text, flags=re.IGNORECASE)
    cleaned = Path(cleaned).name
    cleaned = re.sub(r"[_\-]+", " ", cleaned).strip()

    m_ch = re.match(r"^(?:ch(?:apter)?\s*)0*(\d{1,2})[\s:._\-]+(.+)$", cleaned, flags=re.IGNORECASE)
    if m_ch:
        ch_no = int(m_ch.group(1))
        ch_title = re.sub(r"\s+", " ", m_ch.group(2)).strip().title()
        return f"Ch {ch_no}: {ch_title}"

    m_num = re.match(r"^0*(\d{1,2})[\s:._\-]+([A-Za-z].+)$", cleaned)
    if m_num:
        ch_no = int(m_num.group(1))
        ch_title = re.sub(r"\s+", " ", m_num.group(2)).strip().title()
        return f"Ch {ch_no}: {ch_title}"

    extracted = _extract_pdf_heading_title(text)
    if extracted:
        return extracted

    if cleaned:
        return re.sub(r"\s+", " ", cleaned).title()
    return f"{stem} (p.{max(1, int(page_num or 1))})"

def _find_pdf_file(base_dir: Path, chapter_or_pdf: str | None) -> Path | None:
    if not chapter_or_pdf:
        return None
    raw = str(chapter_or_pdf).strip()
    direct = Path(raw)
    if direct.is_file():
        return direct
    for candidate_root in (base_dir, base_dir / "ncert_books", base_dir / "books", base_dir / "pdfs"):
        if not candidate_root.exists():
            continue
        exact = candidate_root / raw
        if exact.is_file():
            return exact
        for p in candidate_root.rglob("*.pdf"):
            if p.name.lower() == raw.lower() or p.stem.lower() == Path(raw).stem.lower():
                return p
    return None


def _open_in_viewer(db_path: Path, subject: str | None, chapter: str | None, page: int, query: str = "") -> None:
    db_path = Path(db_path).resolve()
    project_dir = Path(__file__).resolve().parent
    pdf_path = _find_pdf_file(project_dir, chapter)

    # First let main.py run if it supports --chapter / --page
    hp = subprocess.run(
        [sys.executable, str(project_dir / "main.py"), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    help_text = (hp.stdout or "") + (hp.stderr or "")
    if "--chapter" in help_text and "--page" in help_text:
        cmd = [
            sys.executable,
            str(project_dir / "main.py"),
            "--db",
            str(db_path),
            "--subject",
            subject or "All",
            "--chapter",
            chapter or "",
            "--page",
            str(max(1, int(page or 1))),
        ]
        if query and "--query" in help_text:
            cmd += ["--query", query]
        subprocess.run(cmd, cwd=str(project_dir), check=False)
        return

    # Direct fallback: launch zathura on the resolved PDF at the requested page
    if pdf_path and pdf_path.is_file():
        pg = max(1, int(page or 1))
        try:
            subprocess.Popen(
                ["zathura", str(pdf_path), "-P", str(pg)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            sys.stdout.write(f"\n  Opened {pdf_path.name} at page {pg} in Zathura.\n")
            sys.stdout.flush()
        except FileNotFoundError:
            sys.stdout.write(f"\n  Zathura not found; PDF located at: {pdf_path} (p.{pg})\n")
            sys.stdout.flush()
    else:
        sys.stdout.write(f"\n  Could not locate PDF file for: {chapter}\n")
        sys.stdout.flush()

def _launch_doubt_solver(db_path: Path, subject: str = "All") -> None:
    db_path = Path(db_path)
    sys.stdout.write("\x1b[2J\x1b[H")
    sys.stdout.flush()

    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    help_text = (help_proc.stdout or "") + (help_proc.stderr or "")

    cmd = [sys.executable, "main.py"]
    if "--db" in help_text and db_path.exists():
        cmd += ["--db", str(db_path)]
    if subject and subject != "All" and "--subject" in help_text:
        cmd += ["--subject", subject]

    tty_in = None
    try:
        if sys.stdin.isatty():
            in_stream = sys.stdin
        else:
            tty_in = open("/dev/tty", "r+", encoding="utf-8", errors="ignore")
            in_stream = tty_in

        try:
            termios.tcflush(in_stream.fileno(), termios.TCIFLUSH)
        except (OSError, termios.error):
            pass

        try:
            proc = subprocess.run(cmd, stdin=in_stream, check=False)
        except KeyboardInterrupt:
            return
        if proc.returncode != 0:
            sys.stdout.write(f"\n[Doubt Solver exited with status {proc.returncode}] Press Enter to return...\n")
            sys.stdout.flush()
            in_stream.readline()
    finally:
        if tty_in is not None:
            tty_in.close()

def _draw_menu(
    title: str,
    subtitle: str,
    items: list[str],
    cursor: int,
    query: str,
    searching: bool,
    footer_hint: str,
) -> None:
    pad = "  "
    pal = _palette()
    c_banner = pal["banner"]
    c_title = pal["title"]
    c_sub = pal["sub"]
    c_rule = pal["rule"]
    c_active = pal["active"]
    c_item = pal["item"]
    c_search = pal["search"]
    c_hint = pal["hint"]
    rst = pal["rst"]

    sys.stdout.write("\x1b[2J\x1b[H\n")
    for b_line in BANNER:
        sys.stdout.write(f"{pad}{c_banner}{b_line}{rst}\n")
    sys.stdout.write("\n")

    sys.stdout.write(f"{pad}{c_title}{title}{rst}\n")
    sys.stdout.write(f"{pad}{c_sub}{subtitle}{rst}\n")
    if searching or query:
        tag = "JUMP SEARCH (type to filter, Enter to lock, Esc to clear)" if searching else "FILTER ACTIVE (/ to edit, Esc to clear)"
        sys.stdout.write(f"{pad}{c_search}/ {query}{rst} {c_hint}[{tag}]{rst}\n")
    sys.stdout.write(f"{pad}{c_rule}" + ("-" * 66) + f"{rst}\n")
    if not items:
        sys.stdout.write(f"{pad}  {c_search}No matching items. Press Esc to clear filter.{rst}\n")
    else:
        for idx, label in enumerate(items):
            if idx == cursor:
                sys.stdout.write(f"{pad}  {c_active}> {label}{rst}\n")
            else:
                sys.stdout.write(f"{pad}    {c_item}{label}{rst}\n")
    sys.stdout.write(f"{pad}{c_rule}" + ("-" * 66) + f"{rst}\n")
    sys.stdout.write(f"{pad}{c_hint}{footer_hint}{rst}\n")
    sys.stdout.flush()


def _select_from_list(
    title: str,
    subtitle: str = "",
    labels: list[str] | None = None,
    footer_hint: str = "",
    disabled_indices: set[int] | None = None,
) -> int | None:
    if not labels:
        return None
    cursor = 0
    query = ""
    searching = False

    while True:
        if query:
            q_low = query.lower()
            filtered = [(i, lbl) for i, lbl in enumerate(labels) if q_low in lbl.lower()]
        else:
            filtered = list(enumerate(labels))

        if filtered:
            cursor = max(0, min(cursor, len(filtered) - 1))
        else:
            cursor = 0

        _draw_menu(
            title=title,
            subtitle=subtitle,
            items=[lbl for _, lbl in filtered],
            cursor=cursor,
            query=query,
            searching=searching,
            footer_hint=footer_hint,
        )

        key = _read_key()
        if searching:
            if key == "ESC":
                query = ""
                searching = False
                cursor = 0
            elif key == "ENTER":
                searching = False
            elif key == "BACKSPACE":
                query = query[:-1]
            elif key == "UP":
                if filtered:
                    cursor = (cursor - 1) % len(filtered)
            elif key == "DOWN":
                if filtered:
                    cursor = (cursor + 1) % len(filtered)
            elif isinstance(key, str) and len(key) == 1 and key.isprintable():
                query += key
            continue

        if key in ("q", "Q"):
            return None
        if key == "/":
            searching = True
        elif key in ("j", "DOWN"):
            if filtered:
                cursor = (cursor + 1) % len(filtered)
        elif key in ("k", "UP"):
            if filtered:
                cursor = (cursor - 1) % len(filtered)
        elif key == "ENTER":
            if filtered:
                return filtered[cursor][0]


def _subject_tag_matches(row_subj: str | None, target_subj: str | None) -> bool:
    if not target_subj or target_subj.strip().lower() == "all":
        return True
    t = target_subj.strip().lower()
    r = (row_subj or "").strip().lower().replace("_", " ")
    if not r:
        return False
    if r == t or r.startswith(t + " ") or t.startswith(r + " "):
        return True
    groups = {
        "physics": ("phys", "keph", "leph"),
        "chemistry": ("chem", "kech", "lech"),
        "maths": ("math", "kemh", "lemh"),
        "biology": ("bio", "kebo", "lebo"),
    }
    for base, prefixes in groups.items():
        if t == base or t.startswith(base):
            return any(r.startswith(p) or f"/{p}" in r for p in prefixes) or base in r
    return t in r


def _search_db_by_subject(db_path: Path, query: str, subject: str | None, limit: int = 5) -> dict:
    db_path = Path(db_path)
    terms = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", query or "") if len(w) >= 2]
    if not db_path.exists() or not terms:
        return {"summary": "", "formulas": [], "references": []}

    conn = sqlite3.connect(str(db_path))
    refs = []
    snippets = []
    formulas = []
    seen_refs = set()

    try:
        # Check pages table if present
        try:
            cols = [c[1] for c in conn.execute("PRAGMA table_info(pages)").fetchall()]
            if cols:
                has_subj = "subject" in cols
                has_pdf = "pdf_filename" in cols
                has_pg = "page_num" in cols
                has_txt = "text" in cols or "content" in cols
                txt_col = "text" if "text" in cols else ("content" if "content" in cols else None)
                if has_pdf and txt_col:
                    subj_sql = "subject" if has_subj else "''"
                    pg_sql = "page_num" if has_pg else "1"
                    rows = conn.execute(
                        f"SELECT {subj_sql}, pdf_filename, {pg_sql}, {txt_col} FROM pages WHERE {txt_col} IS NOT NULL"
                    ).fetchall()
                    scored = []
                    for r_subj, r_pdf, r_pg, r_txt in rows:
                        if not _subject_tag_matches(r_subj, subject):
                            continue
                        low_txt = (r_txt or "").lower()
                        score = sum(low_txt.count(t) for t in terms)
                        if score > 0:
                            scored.append((score, r_subj or subject or "General", r_pdf, int(r_pg or 1), r_txt or ""))
                    scored.sort(key=lambda x: x[0], reverse=True)
                    for _, r_subj, r_pdf, r_pg, r_txt in scored[:limit]:
                        key = (str(r_pdf), int(r_pg))
                        if key not in seen_refs:
                            seen_refs.add(key)
                            refs.append({
                                "subject": r_subj,
                                "pdf_filename": r_pdf,
                                "page_num": r_pg,
                            })
                        for line in r_txt.splitlines():
                            s_line = re.sub(r"\s+", " ", line).strip()
                            if any(t in s_line.lower() for t in terms):
                                if any(sym in s_line for sym in ("=", "Δ", "∆", "→", "⇌", "K_", "pH", "mol")) and len(s_line) < 120:
                                    if s_line not in formulas and len(formulas) < 8:
                                        formulas.append(s_line)
                                if len(snippets) < 4 and len(s_line) >= 25:
                                    snippets.append(s_line)
        except sqlite3.Error:
            pass
    finally:
        conn.close()

    summary = " ".join(snippets[:3]) if snippets else f"Filtered search for '{query}' in {subject or 'All'}."
    return {"summary": summary, "formulas": formulas, "references": refs}

def _prompt_direct_topic(db_path: Path, default_subject: str = "All") -> None:
    db_path = Path(db_path)
    project_dir = Path(__file__).resolve().parent
    subjects = ["All"] + _list_subjects(db_path)
    wanted_default = (default_subject or "All").strip().lower()
    subj_idx = next((i for i, s in enumerate(subjects) if s.lower() == wanted_default), 0)

    tty_io = None
    try:
        if sys.stdin.isatty():
            in_s = sys.stdin
        else:
            tty_io = open("/dev/tty", "r+", encoding="utf-8", errors="ignore")
            in_s = tty_io

        while True:
            current_subj = subjects[subj_idx]
            sys.stdout.write("\x1b[2J\x1b[H\n")
            for b_line in BANNER:
                sys.stdout.write(f"  \x1b[1;36m{b_line}\x1b[0m\n")
            sys.stdout.write("\n  \x1b[1;35mDIRECT TOPIC & FORMULA SEARCH\x1b[0m\n")
            sys.stdout.write(
                f"  \x1b[2;37mActive Subject: \x1b[1;33m{current_subj}\x1b[0m  "
                f"\x1b[2;37m(:s or :s <Subject> to switch, blank + Enter to return)\x1b[0m\n\n"
            )
            sys.stdout.flush()

            try:
                fd = in_s.fileno()
                attrs = termios.tcgetattr(fd)
                attrs[3] = attrs[3] | termios.ICANON | termios.ECHO
                termios.tcsetattr(fd, termios.TCSADRAIN, attrs)
                termios.tcflush(fd, termios.TCIFLUSH)
            except (OSError, termios.error):
                pass

            sys.stdout.write(f"  [{current_subj}] Topic > ")
            sys.stdout.flush()
            raw_line = in_s.readline()
            if not raw_line:
                return
            topic = raw_line.strip()
            if not topic:
                return

            if topic.lower() in (":s", "s", "/s"):
                subj_idx = (subj_idx + 1) % len(subjects)
                continue

            m_subj = re.match(r"^:s\s+(.+)$", topic, flags=re.I)
            if m_subj:
                wanted = m_subj.group(1).strip().lower()
                matched_i = next(
                    (i for i, s in enumerate(subjects) if s.lower() == wanted or s.lower().startswith(wanted)),
                    None,
                )
                if matched_i is not None:
                    subj_idx = matched_i
                else:
                    subj_idx = (subj_idx + 1) % len(subjects)
                continue

            sys.stdout.write(f"\n  \x1b[1;33mSearching {current_subj} NCERT database...\x1b[0m\n\n")
            sys.stdout.flush()

            res = {"summary": "", "formulas": [], "references": []}
            try:
                from solver import format_pdf_display_name, solve_doubt
                raw_res = solve_doubt(topic, subject=current_subj, limit=4, db_path=str(db_path)) or {}
                filtered_refs = []
                for r in (raw_res.get("references") or []):
                    r_subj = r.get("subject") or ""
                    if _subject_tag_matches(r_subj, current_subj):
                        filtered_refs.append(r)
                res = {
                    "summary": raw_res.get("summary") or "",
                    "formulas": raw_res.get("formulas") or [],
                    "references": filtered_refs,
                }
            except Exception:
                format_pdf_display_name = lambda pdf, book="": _clean_chapter_label(pdf or book, 1)

            if not res["references"]:
                db_res = _search_db_by_subject(db_path, topic, current_subj, limit=4)
                if db_res["references"]:
                    res = db_res
                elif not res["summary"]:
                    res["summary"] = f"No matches found for '{topic}' under {current_subj}."

            sys.stdout.write("  \x1b[1;32mSummary:\x1b[0m\n")
            for s_line in (res.get("summary") or "").splitlines():
                for wrapped in re.findall(r".{1,78}(?:\s+|$)", s_line.strip()) or [s_line.strip()]:
                    if wrapped.strip():
                        sys.stdout.write(f"    {wrapped.strip()}\n")

            formulas = res.get("formulas") or []
            if formulas:
                sys.stdout.write("\n  \x1b[1;36mKey Formulas / Equations:\x1b[0m\n")
                for eq in formulas:
                    sys.stdout.write(f"    • {eq}\n")

            refs = res.get("references") or []
            if refs:
                sys.stdout.write(f"\n  \x1b[1;35mMatched Sources ({current_subj}):\x1b[0m\n")
                for idx, ref in enumerate(refs, 1):
                    disp = ref.get("display_name") or format_pdf_display_name(
                        ref.get("pdf_filename"), ref.get("book_name") or ""
                    )
                    pg = ref.get("page_num") or 1
                    r_subj = ref.get("subject") or current_subj
                    sys.stdout.write(f"    [{idx}] [{r_subj}] {disp} — p.{pg}\n")

                top_ref = refs[0]
                pdf_file = top_ref.get("pdf_filename")
                pg_num = max(1, int(top_ref.get("page_num") or 1))
                pdf_path = _find_pdf_file(project_dir, pdf_file)
                if pdf_path and pdf_path.is_file():
                    try:
                        subprocess.Popen(
                            ["zathura", str(pdf_path), "-P", str(pg_num)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        sys.stdout.write(f"\n  \x1b[2;37m[viewer] Opened {pdf_path.name} at p.{pg_num}\x1b[0m\n")
                    except FileNotFoundError:
                        pass

            sys.stdout.write("\n  \x1b[2mPress Enter to search again (or blank Enter on prompt to return)...\x1b[0m ")
            sys.stdout.flush()
            in_s.readline()
    except (EOFError, KeyboardInterrupt):
        return
    finally:
        if tty_io is not None:
            tty_io.close()

def _detect_book_part(item_name: str | None) -> int | None:
    if not item_name:
        return None
    s = str(item_name).strip().lower()
    stem = Path(s).stem.lower()

    # Check folder/path hints first (e.g., part_1 / part_i / book_1 / part_2 / part_ii / book_2)
    if re.search(r"(?:^|[/\_\-\s])(?:part|book|vol)[_\-\s]*(?:1|i)(?:$|[/\_\-\s])", s):
        return 1
    if re.search(r"(?:^|[/\_\-\s])(?:part|book|vol)[_\-\s]*(?:2|ii)(?:$|[/\_\-\s])", s):
        return 2

    # Check NCERT 4-letter + 3-char stem codes (e.g., keph101, kech203, kemh101, 1an, 2ps)
    m = re.search(r"[a-z]{3,6}([12])(?:\d{2}|a\d|an|ps)$", stem)
    if m:
        return int(m.group(1))
    return None

def _extract_pdf_heading_title(raw_name: str | None) -> str | None:
    if not raw_name:
        return None
    project_dir = Path(__file__).resolve().parent
    candidate = Path(raw_name)
    pdf_path = candidate if candidate.is_absolute() else (project_dir / candidate)
    if not pdf_path.is_file():
        matches = list(project_dir.rglob(Path(raw_name).name))
        if not matches:
            return None
        pdf_path = matches[0]

    # Try pypdf / fitz if available, else lightweight text scan
    first_page_text = ""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(pdf_path))
        if len(doc) > 0:
            first_page_text = doc[0].get_text("text") or ""
        doc.close()
    except Exception:
        pass

    if not first_page_text:
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(pdf_path))
            if reader.pages:
                first_page_text = reader.pages[0].extract_text() or ""
        except Exception:
            pass

    if not first_page_text:
        return None

    lines = [re.sub(r"\s+", " ", ln).strip() for ln in first_page_text.splitlines()]
    lines = [ln for ln in lines if len(ln) >= 3 and not ln.lower().startswith(("ncert", "rationalised", "chapter", "unit "))]

    ch_match = re.search(r"(?:CHAPTER|UNIT)\s*(\d{1,2})\s*[:.\-–—]?\s*([A-Z][A-Za-z0-9 ,():\-–—]{2,70})", first_page_text, flags=re.IGNORECASE)
    if ch_match:
        c_num = int(ch_match.group(1))
        c_tit = re.sub(r"\s+", " ", ch_match.group(2)).strip().title()
        return f"Ch {c_num}: {c_tit}"

    if lines:
        head = lines[0][:70]
        return head.title() if head.isupper() else head
    return None


def _chapter_sort_key(item_name: str) -> tuple[int, int, int, str]:
    part = _detect_book_part(item_name) or 9
    stem = Path(item_name).stem.lower()
    known = globals().get("_KNOWN_TITLES") or {}
    label = known.get(stem, "")
    m_ch = re.search(r"\bCh\s+(\d+)\b", label)
    if m_ch:
        return (part, 0, int(m_ch.group(1)), stem)
    m_num = re.search(r"(\d+)(?!.*\d)", stem)
    if m_num:
        return (part, 1, int(m_num.group(1)), stem)
    if "a1" in stem or "appendix" in stem:
        return (part, 2, 1, stem)
    if "an" in stem or "answer" in stem:
        return (part, 2, 2, stem)
    if "ps" in stem or "supplement" in stem:
        return (part, 2, 3, stem)
    return (part, 3, 999, stem)

def _browse_chapters(db_path: Path, subject: str | None = None) -> None:
    db_path = Path(db_path)
    chapters = _list_chapters(db_path, subject=subject)

    if not chapters:
        sys.stdout.write("\x1b[2J\x1b[H\n")
        for b_line in BANNER:
            sys.stdout.write(f"  \x1b[1;36m{b_line}\x1b[0m\n")
        subj_label = subject or "All Subjects"
        sys.stdout.write(
            f"\n  \x1b[1;33mNo chapters found yet for {subj_label} in ncert.db or ncert_books/.\x1b[0m\n"
            f"  \x1b[2;37mPut PDFs inside ncert_books/ and index them in ncert.db so they show up here.\x1b[0m\n\n"
            f"  Press Enter to return to Gyan Yantra... "
        )
        sys.stdout.flush()
        try:
            if sys.stdin.isatty():
                sys.stdin.readline()
            else:
                with open("/dev/tty", "r", encoding="utf-8", errors="ignore") as tf:
                    tf.readline()
        except Exception:
            pass
        return

    chapters = sorted(chapters, key=lambda item: _chapter_sort_key(item[0]))
    raw_labels = [_clean_chapter_label(ch, pg) for ch, pg in chapters]

    display_labels: list[str] = []
    mapped_chapters: list[tuple[str, int] | None] = []
    disabled_rows: set[int] = set()
    seen_part1 = False
    inserted_part2_sep = False

    for (ch_name, pg_num), lbl in zip(chapters, raw_labels):
        part_num = _detect_book_part(ch_name)
        if part_num == 1:
            seen_part1 = True
        elif part_num == 2 and seen_part1 and not inserted_part2_sep:
            row_idx = len(display_labels)
            display_labels.append("  ── Part II ──")
            mapped_chapters.append(None)
            disabled_rows.add(row_idx)
            inserted_part2_sep = True

        display_labels.append(lbl)
        mapped_chapters.append((ch_name, pg_num))

    title = f"{subject.upper()} CHAPTERS" if subject else "ALL SUBJECTS — CHAPTERS"

    while True:
        choice = _select_from_list(
            title=title,
            subtitle=f"DB: {db_path.name}  |  Pick a chapter to open its PDF page",
            labels=display_labels,
            footer_hint="[j/k or Up/Down] Move  [/] Jump Search  [Enter] Select  [q/Esc] Back",
            disabled_indices=disabled_rows,
        )
        if choice is None:
            return
        picked = mapped_chapters[choice]
        if picked is None:
            continue
        ch_name, pg_num = picked
        _open_in_viewer(db_path, subject=subject, chapter=ch_name, page=pg_num)

def _choose_subject(db_path: Path, current: str) -> str:
    options = ["All"] + _list_subjects(db_path)
    idx = _select_from_list(
        title="SELECT SUBJECT",
        subtitle=f"Current Subject: {current}  |  Pick which subject you want to study right now",
        labels=options,
        footer_hint="[j/k or Up/Down] Move  [Enter] Confirm Subject  [q] Back",
    )
    if idx is None:
        return current
    return options[idx]


def run_menu(db_path: Path = DEFAULT_DB_PATH) -> None:
    db_path = Path(db_path)
    active_subject = "All"

    while True:
        browse_lbl = "Browse All Chapters" if active_subject == "All" else f"Browse {active_subject} Chapters"
        hub_items = [
            f"Subject: {active_subject}  [Change Subject]",
            f"NCERT Doubt Solver ({active_subject})",
            f"Direct Topic & Formula Search ({active_subject})",
            browse_lbl,
        ]

        choice = _select_from_list(
            title="GYAN YANTRA — MAIN HUB",
            subtitle=f"Class 11 Exhibition  |  Active Subject: {active_subject}  |  DB: {db_path.name}",
            labels=hub_items,
            footer_hint="[j/k or Up/Down] Move  [/] Jump Search  [Enter] Open  [q] Exit",
        )

        if choice is None:
            sys.stdout.write("\x1b[2J\x1b[H")
            sys.stdout.flush()
            return

        if choice == 0:
            active_subject = _choose_subject(db_path, active_subject)
        elif choice == 1:
            _launch_doubt_solver(db_path, subject=active_subject)
        elif choice == 2:
            _prompt_direct_topic(db_path, default_subject=active_subject)
        elif choice == 3:
            _browse_chapters(db_path, subject=None if active_subject == "All" else active_subject)

if __name__ == "__main__":
    try:
        arg_db = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(DEFAULT_DB_PATH)
        run_menu(arg_db)
    except KeyboardInterrupt:
        sys.stdout.write("\n")
        sys.stdout.flush()


def run_yazi_menu(db_path: Path = DEFAULT_DB_PATH, subject: str | None = None, *args, **kwargs):
    """Compatibility entry point imported by main.py."""
    target_db = Path(db_path) if db_path else Path(DEFAULT_DB_PATH)
    if subject and subject != "All":
        _browse_chapters(target_db, subject=subject)
        return None
    return run_menu(target_db)
