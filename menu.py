from __future__ import annotations
import os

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

def _select_from_list(title: str, subtitle: str, labels: list[str], footer_hint: str = "") -> int | None:
    if not labels:
        return None

    idx = 0
    scroll_top = 0
    pal = _palette() if callable(globals().get("_palette")) else {}
    banner_lines = globals().get("BANNER") if isinstance(globals().get("BANNER"), (list, tuple)) else []
    read_key_fn = globals().get("_read_key")

    accent = pal.get("accent", "\x1b[1;36m")
    border_c = pal.get("border", pal.get("dim", "\x1b[2m"))
    title_c = pal.get("title", pal.get("bold", "\x1b[1;37m"))
    sub_c = pal.get("subtitle", pal.get("dim", "\x1b[2m"))
    sel_bg = pal.get("selected_bg", pal.get("hi_bg", "\x1b[46m"))
    sel_fg = pal.get("selected_fg", pal.get("hi_fg", "\x1b[1;30m"))
    text_c = pal.get("text", pal.get("fg", "\x1b[0m"))
    hint_c = pal.get("hint", pal.get("dim", "\x1b[2m"))
    reset = "\x1b[0m"

    def _render() -> int:
        nonlocal scroll_top
        try:
            cols, rows = os.get_terminal_size()
        except OSError:
            cols, rows = 80, 24

        show_banner = bool(banner_lines) and rows >= 20
        banner_h = (len(banner_lines) + 1) if show_banner else 0
        chrome_h = banner_h + 7
        vis_count = max(4, min(len(labels), rows - chrome_h))

        if idx < scroll_top:
            scroll_top = idx
        elif idx >= scroll_top + vis_count:
            scroll_top = idx - vis_count + 1
        scroll_top = max(0, min(scroll_top, max(0, len(labels) - vis_count)))

        visible_slice = labels[scroll_top : scroll_top + vis_count]
        rows_data: list[tuple[str, bool]] = [(title, False)]
        if subtitle:
            rows_data.append((subtitle, False))
        for offset, item_lbl in enumerate(visible_slice):
            real_i = scroll_top + offset
            num_str = f"{real_i + 1}." if real_i < 9 else "  "
            rows_data.append((f"{num_str:<3} {item_lbl}", real_i == idx))

        box_inner = min(max(*(len(t) for t, _ in rows_data), 44), max(40, cols - 8))
        left_pad = max(1, (cols - (box_inner + 4)) // 2)
        pad = " " * left_pad

        out: list[str] = ["\x1b[2J\x1b[H\n"]
        if show_banner:
            for b_line in banner_lines:
                b_pad = max(0, (cols - len(b_line)) // 2)
                out.append(" " * b_pad + f"{accent}{b_line}{reset}\n")
            out.append("\n")

        out.append(f"{pad}{border_c}╭{'─' * (box_inner + 2)}╮{reset}\n")
        for r_idx, (txt, is_sel) in enumerate(rows_data):
            cell = txt[:box_inner].ljust(box_inner)
            if is_sel:
                out.append(f"{pad}{border_c}│{reset} {sel_bg}{sel_fg}{cell}{reset} {border_c}│{reset}\n")
            elif r_idx == 0:
                out.append(f"{pad}{border_c}│{reset} {title_c}{cell}{reset} {border_c}│{reset}\n")
            elif subtitle and r_idx == 1:
                out.append(f"{pad}{border_c}│{reset} {sub_c}{cell}{reset} {border_c}│{reset}\n")
            else:
                out.append(f"{pad}{border_c}│{reset} {text_c}{cell}{reset} {border_c}│{reset}\n")
            if (subtitle and r_idx == 1) or (not subtitle and r_idx == 0):
                out.append(f"{pad}{border_c}├{'─' * (box_inner + 2)}┤{reset}\n")
        out.append(f"{pad}{border_c}╰{'─' * (box_inner + 2)}╯{reset}\n")

        if len(labels) > vis_count:
            out.append(f"{pad}  {hint_c}Showing {scroll_top + 1}-{scroll_top + len(visible_slice)} of {len(labels)}{reset}\n")
        if footer_hint:
            out.append(f"{pad}  {hint_c}{footer_hint}{reset}\n")

        sys.stdout.write("".join(out))
        sys.stdout.flush()
        return vis_count

    if not callable(read_key_fn):
        _render()
        while True:
            try:
                raw = input("  Select option (Enter = 1, q = back): ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return None
            if raw in ("q", "quit", "exit"):
                return None
            if raw == "":
                return 0
            if raw.isdigit() and 1 <= int(raw) <= len(labels):
                return int(raw) - 1

    while True:
        vis_count = _render()
        try:
            key = read_key_fn()
        except (EOFError, KeyboardInterrupt):
            return None

        if key in ("UP", "k", "K"):
            idx = (idx - 1) % len(labels)
        elif key in ("DOWN", "j", "J"):
            idx = (idx + 1) % len(labels)
        elif key in ("PGUP", "PAGE_UP"):
            idx = max(0, idx - vis_count)
        elif key in ("PGDN", "PAGE_DOWN"):
            idx = min(len(labels) - 1, idx + vis_count)
        elif key in ("ENTER", "\r", "\n"):
            return idx
        elif key in ("q", "Q", "ESC"):
            return None
        elif isinstance(key, str) and key.isdigit():
            n = int(key)
            if 1 <= n <= len(labels):
                return n - 1

def _db_tables_and_cols(conn: sqlite3.Connection) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    cur = conn.cursor()
    for (tname,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        if tname.startswith("sqlite_"):
            continue
        out[tname] = [r[1] for r in cur.execute(f"PRAGMA table_info({tname})")]
    return out


def _pick_col(cols: list[str], candidates: list[str]) -> str | None:
    low_map = {c.lower(): c for c in cols}
    for cand in candidates:
        if cand.lower() in low_map:
            return low_map[cand.lower()]
    return None


def _offline_topic_and_formula_search(db_path: Path, default_subject: str = "All", books_dir=None) -> None:
    db_file = _resolve_db_file(db_path)
    subj_arg = None if (not default_subject or str(default_subject).strip().lower() in ("", "all")) else default_subject.strip()
    pal = _palette() if callable(globals().get("_palette")) else {}
    accent = pal.get("accent", "\x1b[1;36m")
    dim = pal.get("dim", "\x1b[2m")
    reset = "\x1b[0m"

    try:
        from solver import solve_doubt, _extract_formula_lines, format_pdf_display_name
    except Exception:
        solve_doubt = None
        _extract_formula_lines = None
        format_pdf_display_name = lambda pdf, fb="": (fb or pdf or "NCERT")

    while True:
        sys.stdout.write("\x1b[2J\x1b[H")
        sys.stdout.write(f"\n  {accent}DIRECT TOPIC & FORMULA SEARCH ({default_subject}){reset}\n")
        sys.stdout.write(f"  {dim}Offline NCERT Index + Formula Extractor   •   'q' to return to Hub{reset}\n")
        sys.stdout.write("  " + "─" * 62 + "\n")
        sys.stdout.flush()

        try:
            raw_q = input("  Topic / Formula > ").strip()
        except (EOFError, KeyboardInterrupt):
            return

        if not raw_q or raw_q.lower() in ("q", "quit", "exit", ":q"):
            return

        norm_q = _normalize_offline_query(raw_q) if "_normalize_offline_query" in globals() else raw_q
        if norm_q.lower() != raw_q.lower():
            sys.stdout.write(f"  {dim}[Normalized query → {norm_q}]{reset}\n")

        sys.stdout.write("  " + "─" * 62 + "\n")
        found_any = False

        if callable(solve_doubt):
            try:
                res = solve_doubt(norm_q, subject=subj_arg, limit=3, db_path=str(db_file))
                if isinstance(res, dict) and res.get("found"):
                    found_any = True
                    forms = res.get("formulas") or []
                    if forms:
                        sys.stdout.write(f"  {accent}Key Formulas / Equations:{reset}\n")
                        for f_item in forms[:4]:
                            sys.stdout.write(f"    • {f_item}\n")
                        sys.stdout.write("\n")

                    refs = res.get("references") or []
                    for idx, r in enumerate(refs[:3], 1):
                        ch_lbl = r.get("display_name") or format_pdf_display_name(r.get("pdf_filename"), r.get("book_name") or "")
                        pg_lbl = r.get("page_num")
                        snip = re.sub(r"\s+", " ", str(r.get("snippet") or "")).strip()
                        sys.stdout.write(f"  {accent}[{idx}] {ch_lbl}{reset}  {dim}({r.get('subject')} • p.{pg_lbl}){reset}\n")
                        if snip:
                            sys.stdout.write(f"      {snip[:240]}\n")
                        if callable(_extract_formula_lines) and snip:
                            extra_f = _extract_formula_lines([snip], query=norm_q, max_items=2)
                            for ef in extra_f:
                                if ef not in forms:
                                    sys.stdout.write(f"      Formula: {ef}\n")
                        sys.stdout.write("\n")
            except Exception as exc:
                sys.stdout.write(f"  Search error: {exc}\n")

        if not found_any:
            sys.stdout.write(f"  No offline topic or formula matches found for '{norm_q}'.\n")

        sys.stdout.write("  " + "─" * 62 + "\n")
        try:
            input("  Press Enter to search again (or q to return)... ")
        except (EOFError, KeyboardInterrupt):
            return

def _resolve_db_file(db_path: Path | None) -> Path:
    candidates = []
    if db_path:
        candidates.append(Path(db_path))
    if "DEFAULT_DB_PATH" in globals():
        candidates.append(Path(globals()["DEFAULT_DB_PATH"]))
    candidates.extend([
        Path("/home/bhavesh/Project/ncert.db"),
        Path("/home/bhavesh/Project/data/ncert.db"),
    ])
    for c in candidates:
        if c.exists() and c.stat().st_size > 0:
            return c
    found = sorted(Path("/home/bhavesh/Project").rglob("*.db"))
    return found[0] if found else Path(db_path or "ncert.db")


def _offline_browse_chapters(db_path: Path, subject: str | None = None, books_dir=None) -> None:
    db_file = _resolve_db_file(db_path)
    subj_filter = subject.strip() if (subject and str(subject).strip().lower() not in ("", "all")) else None
    pal = _palette() if callable(globals().get("_palette")) else {}
    accent = pal.get("accent", "\x1b[1;36m")
    dim = pal.get("dim", "\x1b[2m")
    reset = "\x1b[0m"

    try:
        from solver import NCERT_PDF_LABELS, format_pdf_display_name, _solver_subject_matches
    except Exception:
        NCERT_PDF_LABELS = {}
        format_pdf_display_name = lambda pdf, fb="": (fb or Path(pdf or "").stem or "NCERT Chapter")
        _solver_subject_matches = lambda r_s, t_s: (not t_s or str(t_s).lower() == "all" or str(t_s).lower() in str(r_s or "").lower())

    # tuple: (subject, display_chapter_name, pdf_filename, book_name)
    chapters: list[tuple[str, str, str, str]] = []
    seen: set[tuple[str, str]] = set()

    if db_file.exists():
        try:
            conn = sqlite3.connect(str(db_file))
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT DISTINCT subject, book_name, pdf_filename FROM pages ORDER BY subject, pdf_filename, book_name"
            ).fetchall()
            conn.close()

            for r_subj, r_book, r_pdf in rows:
                s_val = str(r_subj or "PCM").strip()
                if subj_filter and not _solver_subject_matches(s_val, subj_filter):
                    continue
                pdf_val = str(r_pdf or "").strip()
                book_val = str(r_book or "").strip()
                base_pdf = Path(pdf_val).name.lower() if pdf_val else ""
                if base_pdf in NCERT_PDF_LABELS:
                    chap_title = NCERT_PDF_LABELS[base_pdf]
                else:
                    chap_title = format_pdf_display_name(pdf_val, book_val)
                key = (s_val.lower(), chap_title.lower())
                if chap_title and key not in seen:
                    seen.add(key)
                    chapters.append((s_val, chap_title, pdf_val, book_val))
        except Exception as exc:
            sys.stdout.write(f"\n  DB chapter query error: {exc}\n")

    if not chapters:
        sys.stdout.write(f"\n  No chapters found for subject '{subj_filter or 'All'}' in {db_file.name}.\n")
        sys.stdout.flush()
        try:
            input("  Press Enter to return...")
        except (EOFError, KeyboardInterrupt):
            pass
        return

    labels = [f"[{s}] {c}" for s, c, _, _ in chapters]
    while True:
        picked = _select_from_list(
            title="BROWSE CHAPTERS",
            subtitle=f"Subject: {subj_filter or 'All'}   •   {len(chapters)} chapters   •   {db_file.name}",
            labels=labels,
            footer_hint="[1-9] Quick Pick   [j/k or ↑/↓] Move   [Enter] Open Chapter   [q] Back",
        )
        if picked is None:
            return

        s_sel, c_sel, pdf_sel, book_sel = chapters[picked]
        sys.stdout.write("\x1b[2J\x1b[H")
        sys.stdout.write(f"\n  {accent}{c_sel}{reset}  {dim}({s_sel} • {pdf_sel or book_sel}){reset}\n")
        sys.stdout.write("  " + "─" * 62 + "\n")

        first_page = 1
        shown = 0
        try:
            conn = sqlite3.connect(str(db_file))
            cur = conn.cursor()
            if pdf_sel:
                sec_rows = cur.execute(
                    "SELECT page_num, content FROM pages WHERE pdf_filename = ? ORDER BY CAST(page_num AS INTEGER) ASC LIMIT 6",
                    (pdf_sel,),
                ).fetchall()
            else:
                sec_rows = cur.execute(
                    "SELECT page_num, content FROM pages WHERE book_name = ? ORDER BY CAST(page_num AS INTEGER) ASC LIMIT 6",
                    (book_sel,),
                ).fetchall()
            conn.close()

            for p_num, body in sec_rows:
                shown += 1
                clean_b = re.sub(r"\s+", " ", str(body or "")).strip()
                if shown == 1 and p_num is not None:
                    try:
                        first_page = max(1, int(p_num))
                    except Exception:
                        first_page = 1
                sys.stdout.write(f"  {accent}Page {p_num}:{reset} {clean_b[:260]}\n\n")
        except Exception as exc:
            sys.stdout.write(f"  Error reading pages: {exc}\n")

        if shown == 0:
            sys.stdout.write("  No page text found for this chapter.\n")

        sys.stdout.write("  " + "─" * 62 + "\n")
        open_viewer_fn = globals().get("_open_in_viewer")
        find_pdf_fn = globals().get("_find_pdf_file")
        if pdf_sel and callable(open_viewer_fn):
            try:
                ans = input("  Open PDF at page " + str(first_page) + "? [y/N/Enter]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return
            if ans in ("y", "yes"):
                pdf_target = Path(pdf_sel)
                if callable(find_pdf_fn) and not pdf_target.exists():
                    try:
                        found = find_pdf_fn(pdf_sel, books_dir) if books_dir else find_pdf_fn(pdf_sel)
                        if found:
                            pdf_target = Path(found)
                    except Exception:
                        pass
                try:
                    open_viewer_fn(pdf_target, first_page)
                except TypeError:
                    try:
                        open_viewer_fn(str(pdf_target), first_page)
                    except Exception:
                        pass
        else:
            try:
                input("  Press Enter to return to chapter list... ")
            except (EOFError, KeyboardInterrupt):
                return

def _browse_chapters(db_path: Path, subject: str | None = None) -> None:
    import curses
    import sqlite3

    proj_dir = Path(__file__).resolve().parent
    pdf_files = sorted(proj_dir.rglob("*.pdf"))
    raw_entries = []
    seen = set()

    noise_words = (
        "appendix",
        "answers",
        "problem supplement",
        "supplementary material",
        "bibliography",
        "index",
    )

    class11_codes = {}
    if "_KNOWN_TITLES" in globals() and isinstance(globals()["_KNOWN_TITLES"], dict):
        for code, k_title in globals()["_KNOWN_TITLES"].items():
            c_low = str(code).strip().lower()
            if c_low.startswith(("keph", "kech", "kemh")):
                class11_codes[c_low] = str(k_title).strip()

    class11_title_norms = {
        re.sub(r"\s+", " ", re.sub(r"^\s*ch(?:apter)?\s*\d+\s*[:\.-]?\s*", "", t, flags=re.I).strip().lower()): c
        for c, t in class11_codes.items()
    }

    def _is_class11(title: str, pdf_p: Path | None, code_hint: str | None, db_cls: str | None = None) -> bool:
        blob = f"{db_cls or ''} {code_hint or ''} {pdf_p.as_posix() if pdf_p else ''}".lower()
        if any(tok in blob for tok in ("leph", "lech", "lemh", "class_12", "class 12", "/12", "xii")):
            return False
        if any(tok in blob for tok in ("keph", "kech", "kemh", "class_11", "class 11", "/11", "xi")):
            return True
        norm_t = re.sub(r"\s+", " ", re.sub(r"^\s*ch(?:apter)?\s*\d+\s*[:\.-]?\s*", "", str(title or ""), flags=re.I).strip().lower())
        return norm_t in class11_title_norms

    def _norm_subj(s: str | None) -> str | None:
        if not s:
            return None
        low = str(s).strip().lower()
        if "bio" in low:
            return None
        if "phys" in low:
            return "Physics"
        if "chem" in low:
            return "Chemistry"
        if "math" in low:
            return "Maths"
        return str(s).strip().title()

    def _is_noise(title: str) -> bool:
        t = (title or "").strip().lower()
        if not t or t.startswith("part ") or t.startswith("a.2."):
            return True
        return any(t.startswith(w) or f" {w}" in t for w in noise_words)

    def _clean_title(raw_t: str, pg: int = 1) -> str:
        t = str(raw_t or "").strip()
        if "_clean_chapter_label" in globals() and callable(globals()["_clean_chapter_label"]):
            try:
                t = globals()["_clean_chapter_label"](t, pg)
            except Exception:
                pass
        return re.sub(r"\s+", " ", str(t)).strip()

    def _extract_ch_num(title: str, pdf_p: Path | None, code_hint: str | None, fallback_idx: int) -> int:
        m = re.search(r"\bch(?:apter)?\s*[:\.]?\s*(\d+)", str(title or ""), re.I)
        if m:
            return int(m.group(1))
        src_code = f"{code_hint or ''} {pdf_p.stem if pdf_p else ''}".lower()
        m_code = re.search(r"(?:keph|kech|kemh)(\d)(\d{2})", src_code)
        if m_code:
            return int(m_code.group(2))
        return 9000 + fallback_idx

    def _find_best_pdf(title: str, subj: str, db_pdf: str | None, code_hint: str | None) -> Path | None:
        if db_pdf:
            cand = Path(str(db_pdf))
            if not cand.is_absolute():
                cand = proj_dir / cand
            if cand.exists() and "leph" not in cand.as_posix().lower() and "lech" not in cand.as_posix().lower() and "lemh" not in cand.as_posix().lower():
                return cand

        norm_t = re.sub(r"\s+", " ", re.sub(r"^\s*ch(?:apter)?\s*\d+\s*[:\.-]?\s*", "", str(title or ""), flags=re.I).strip().lower())
        codes = []
        if code_hint:
            codes.extend([c.strip().lower() for c in code_hint.split(",") if c.strip().lower().startswith(("keph", "kech", "kemh"))])
        if norm_t in class11_title_norms:
            codes.append(class11_title_norms[norm_t])

        for c in codes:
            for f in pdf_files:
                if f.stem.lower() == c or f.stem.lower().startswith(c + "_"):
                    return f

        subj_low = (subj or "").lower()
        subj_pdfs = [
            f for f in pdf_files
            if subj_low[:4] in f.as_posix().lower()
            and not any(x in f.as_posix().lower() for x in ("leph", "lech", "lemh", "class_12", "/12"))
        ] or [
            f for f in pdf_files
            if not any(x in f.as_posix().lower() for x in ("leph", "lech", "lemh", "class_12", "/12"))
        ]

        clean_topic = re.sub(r"^\s*ch(?:apter)?\s*\d+\s*[:\.-]?\s*", "", str(title or ""), flags=re.I)
        stop = {"chapter", "some", "basic", "principles", "techniques", "introduction", "three", "dimensional", "systems", "system", "and", "the", "of", "in", "on", "to"}
        keywords = [w.lower() for w in re.findall(r"[a-zA-Z]{4,}", clean_topic) if w.lower() not in stop]
        best_file = None
        best_score = 0
        for f in subj_pdfs:
            stem_words = set(re.findall(r"[a-zA-Z]{3,}", f.stem.lower()))
            score = sum(1 for kw in keywords if any(kw in sw or sw in kw for sw in stem_words))
            if score > best_score:
                best_score = score
                best_file = f
        if best_file and best_score > 0:
            return best_file

        return None

    def _put_str(scr, y: int, x: int, txt: str, attr: int = 0) -> None:
        h, w = scr.getmaxyx()
        if y < 0 or y >= h or x >= w:
            return
        if x < 0:
            txt = txt[-x:]
            x = 0
        avail = w - x - 1
        if avail <= 0:
            return
        try:
            scr.addnstr(y, x, txt[:avail], avail, attr)
        except curses.error:
            pass

    target_db = Path(db_path) if db_path else (proj_dir / "ncert.db")
    if target_db.exists():
        try:
            conn = sqlite3.connect(str(target_db))
            cur = conn.cursor()
            tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                cols = [c[1] for c in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
                c_low = {c.lower(): c for c in cols}
                chap_col = c_low.get("chapter") or c_low.get("chapter_title") or c_low.get("chap_title") or c_low.get("title")
                subj_col = c_low.get("subject") or c_low.get("subj")
                page_col = c_low.get("page_num") or c_low.get("page") or c_low.get("start_page")
                pdf_col = c_low.get("pdf_path") or c_low.get("pdf") or c_low.get("file_path") or c_low.get("path")
                code_col = c_low.get("book_code") or c_low.get("code") or c_low.get("book")
                cls_col = c_low.get("class") or c_low.get("std") or c_low.get("standard") or c_low.get("grade")
                if not chap_col:
                    continue
                sel = [chap_col] + [c for c in (subj_col, page_col, pdf_col, code_col, cls_col) if c]
                for row in cur.execute(f"SELECT DISTINCT {', '.join(sel)} FROM {tbl}").fetchall():
                    rec = dict(zip(sel, row))
                    subj = _norm_subj(rec.get(subj_col) if subj_col else subject)
                    if not subj:
                        continue
                    pg = int(rec.get(page_col) or 1) if page_col else 1
                    title = _clean_title(rec.get(chap_col) or "", pg)
                    if _is_noise(title):
                        continue
                    code_hint = str(rec.get(code_col) or "").strip() if code_col else None
                    db_cls = str(rec.get(cls_col) or "").strip() if cls_col else None
                    resolved_pdf = _find_best_pdf(title, subj, rec.get(pdf_col) if pdf_col else None, code_hint)
                    if not _is_class11(title, resolved_pdf, code_hint, db_cls):
                        continue
                    ch_num = _extract_ch_num(title, resolved_pdf, code_hint, len(raw_entries))
                    key = (subj.lower(), re.sub(r"[^a-z0-9]+", "", title.lower()))
                    if key in seen:
                        continue
                    seen.add(key)
                    raw_entries.append({
                        "subject": subj,
                        "title": title,
                        "page": max(1, pg),
                        "pdf_path": str(resolved_pdf) if resolved_pdf else None,
                        "_ch_num": ch_num,
                    })
            conn.close()
        except Exception:
            pass

    for c_code, k_title in class11_codes.items():
        if _is_noise(k_title):
            continue
        subj = "Physics" if c_code.startswith("keph") else ("Chemistry" if c_code.startswith("kech") else "Maths")
        key = (subj.lower(), re.sub(r"[^a-z0-9]+", "", k_title.lower()))
        if key not in seen:
            seen.add(key)
            resolved_pdf = _find_best_pdf(k_title, subj, None, c_code)
            raw_entries.append({
                "subject": subj,
                "title": k_title,
                "page": 1,
                "pdf_path": str(resolved_pdf) if resolved_pdf else None,
                "_ch_num": _extract_ch_num(k_title, resolved_pdf, c_code, len(raw_entries)),
            })

    active_filter = _norm_subj(subject)
    if active_filter:
        filtered = [e for e in raw_entries if e["subject"].lower() == active_filter.lower()]
        if filtered:
            raw_entries = filtered

    order_map = {"Physics": 0, "Chemistry": 1, "Maths": 2}
    raw_entries.sort(key=lambda x: (
        order_map.get(x["subject"], 9),
        x.get("_ch_num", 9999),
        x.get("page", 1),
        x["title"].lower(),
    ))

    def _format_ch_display(item: dict, seq_num: int) -> str:
        body = re.sub(r"^\s*ch(?:apter)?\s*\d+\s*[:\.-]?\s*", "", str(item.get("title") or ""), flags=re.I).strip()
        if not body:
            body = str(item.get("title") or "").strip()
        return f"CH {seq_num:02d}: {body}"

    logo_lines = ['  ██████╗██╗  ██╗ █████╗ ██████╗ ████████╗███████╗██████╗ ███████╗', ' ██╔════╝██║  ██║██╔══██╗██╔══██╗╚══██╔══╝██╔════╝██╔══██╗██╔════╝', ' ██║     ███████║███████║██████╔╝   ██║   █████╗  ██████╔╝███████╗', ' ██║     ██╔══██║██╔══██║██╔═══╝    ██║   ██╔══╝  ██╔══██╗╚════██║', ' ╚██████╗██║  ██║██║  ██║██║        ██║   ███████╗██║  ██║███████║', '  ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝        ╚═╝   ╚══════╝╚═╝  ╚═╝╚══════╝']

    def _wide_subj_line(subj_name: str, total_w: int) -> str:
        mid_txt = f"  {subj_name.upper()}  "
        eq_len = max(14, min(38, (total_w - len(mid_txt) - 2) // 2))
        return ("=" * eq_len) + mid_txt + ("=" * eq_len)

    def _curses_ui(scr):
        curses.curs_set(0)
        scr.nodelay(False)
        scr.keypad(True)
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_CYAN, -1)
            curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_WHITE)
            curses.init_pair(3, curses.COLOR_YELLOW, -1)

        search_q = ""
        in_search = False
        cursor = 0
        scroll = 0
        status_msg = ""

        while True:
            scr.erase()
            h, w = scr.getmaxyx()
            q = search_q.strip().lower()
            items = [
                it for it in raw_entries
                if not q or q in it["title"].lower() or q in it["subject"].lower()
            ]
            if not items:
                items = [{"subject": active_filter or "Class 11 PCM", "title": "No matching Class 11 chapters", "page": 1, "pdf_path": None, "_ch_num": 1}]
            cursor = max(0, min(cursor, len(items) - 1))

            top_pad = 2 if h >= 30 else (1 if h >= 22 else 0)
            logo_top = top_pad
            for idx_l, l_txt in enumerate(logo_lines):
                if logo_top + idx_l < max(1, h - 4):
                    px = max(0, (w - len(l_txt)) // 2)
                    _put_str(scr, logo_top + idx_l, px, l_txt, curses.A_BOLD | (curses.color_pair(1) if curses.has_colors() else 0))

            status_y = min(h - 2, logo_top + len(logo_lines))
            sub_info = f"Class 11 | Subject: {active_filter or 'All PCM'}" + (f"  |  Filter: /{search_q}" if search_q else "") + (f"  |  {status_msg}" if status_msg else "")
            _put_str(scr, status_y, max(0, (w - len(sub_info)) // 2), sub_info, curses.A_DIM)

            body_start_y = status_y + 1
            body_h = max(3, (h - 1) - body_start_y)

            grouped = {}
            for flat_idx, it in enumerate(items):
                grouped.setdefault(it["subject"], []).append((flat_idx, it))

            subj_list = [s for s in ("Physics", "Chemistry", "Maths") if s in grouped] + [
                s for s in grouped if s not in ("Physics", "Chemistry", "Maths")
            ]

            rows = []
            banner_row_by_subj = {}
            for s_name in subj_list:
                banner_row_by_subj[s_name] = len(rows)
                rows.append(("banner", _wide_subj_line(s_name, w), s_name))
                s_items = grouped[s_name]
                numbered = [
                    (_format_ch_display(it, seq_i), flat_i, it)
                    for seq_i, (flat_i, it) in enumerate(s_items, start=1)
                ]
                split_at = (len(numbered) + 1) // 2
                left_col = numbered[:split_at]
                right_col = numbered[split_at:]
                n_pairs = max(len(left_col), len(right_col))
                for r_i in range(n_pairs):
                    l_cell = left_col[r_i] if r_i < len(left_col) else None
                    r_cell = right_col[r_i] if r_i < len(right_col) else None
                    rows.append(("pair", l_cell, r_cell))
                rows.append(("spacer", "", None))

            cur_row = 0
            cur_subj = items[cursor]["subject"]
            for r_idx, r_obj in enumerate(rows):
                if r_obj[0] == "pair":
                    for cell in (r_obj[1], r_obj[2]):
                        if cell and cell[1] == cursor:
                            cur_row = r_idx
                            break

            if cursor == 0:
                scroll = 0
            else:
                subj_banner_idx = banner_row_by_subj.get(cur_subj, 0)
                if cur_row < scroll:
                    scroll = subj_banner_idx if subj_banner_idx <= cur_row else cur_row
                elif cur_row >= scroll + body_h:
                    scroll = cur_row - body_h + 1

            scroll = max(0, min(scroll, max(0, len(rows) - body_h)))

            sep_str = "   |    "
            col_w = max(18, min(40, (w - len(sep_str) - 10) // 2))
            total_inner_w = col_w + len(sep_str) + col_w + 2
            box_left_x = max(1, (w - (total_inner_w + 2)) // 2)
            block_start_x = box_left_x + 2
            sep_x = block_start_x + col_w
            right_x = sep_x + len(sep_str)
            box_right_x = box_left_x + total_inner_w + 1

            box_attr = curses.color_pair(1) if curses.has_colors() else curses.A_DIM
            max_inner = max(1, body_h - 2)
            remaining_rows = max(1, len(rows) - scroll)
            inner_h = min(max_inner, remaining_rows)
            visible_rows = inner_h
            top_border_y = body_start_y
            inner_start_y = body_start_y + 1
            bot_border_y = inner_start_y + inner_h

            _put_str(scr, top_border_y, box_left_x, "╭" + ("─" * total_inner_w) + "╮", box_attr)
            for b_y in range(inner_start_y, bot_border_y):
                _put_str(scr, b_y, box_left_x, "│", box_attr)
                _put_str(scr, b_y, box_right_x, "│", box_attr)
            _put_str(scr, bot_border_y, box_left_x, "╰" + ("─" * total_inner_w) + "╯", box_attr)

            for off in range(inner_h):
                r_idx = scroll + off
                y = inner_start_y + off
                if r_idx >= len(rows):
                    break
                rtype, a, b = rows[r_idx]
                if rtype == "banner":
                    b_disp = a[:total_inner_w]
                    pad_x = box_left_x + 1 + max(0, (total_inner_w - len(b_disp)) // 2)
                    _put_str(scr, y, pad_x, b_disp, curses.A_BOLD | (curses.color_pair(3) if curses.has_colors() else 0))
                elif rtype == "pair":
                    _put_str(scr, y, sep_x, sep_str, curses.A_BOLD)
                    for x_pos, cell in ((block_start_x, a), (right_x, b)):
                        if cell is None:
                            _put_str(scr, y, x_pos, " " * col_w, 0)
                            continue
                        disp_label, flat_i, it = cell
                        selected = (flat_i == cursor)
                        padded = disp_label[:col_w].ljust(col_w)
                        attr = (curses.color_pair(2) | curses.A_BOLD) if (selected and curses.has_colors()) else (curses.A_REVERSE if selected else 0)
                        _put_str(scr, y, x_pos, padded, attr)

            foot = " [hjkl / Arrows] Move  [/] Search  [Enter] Open PDF  [q/Esc] Back "
            if in_search:
                foot = f" Search: {search_q}_   [Enter] Done  [Esc] Clear "
            _put_str(scr, max(0, h - 1), max(0, (w - len(foot)) // 2), foot, curses.A_DIM)
            scr.refresh()

            key = scr.getch()
            if in_search:
                if key in (10, 13):
                    in_search = False
                    cursor = 0
                    scroll = 0
                elif key == 27:
                    search_q = ""
                    in_search = False
                    cursor = 0
                    scroll = 0
                elif key in (curses.KEY_BACKSPACE, 127, 8):
                    search_q = search_q[:-1]
                elif 32 <= key <= 126:
                    search_q += chr(key)
                continue

            if key in (ord("q"), 27):
                return
            elif key == ord("/"):
                in_search = True
            elif key in (ord("j"), curses.KEY_DOWN):
                cursor = min(len(items) - 1, cursor + 1)
            elif key in (ord("k"), curses.KEY_UP):
                cursor = max(0, cursor - 1)
            elif key in (ord("h"), curses.KEY_LEFT):
                # Move to same row in left column if currently in right column
                for r_obj in rows:
                    if r_obj[0] == "pair":
                        l_cell, r_cell = r_obj[1], r_obj[2]
                        if r_cell and r_cell[1] == cursor and l_cell:
                            cursor = l_cell[1]
                            break
            elif key in (ord("l"), curses.KEY_RIGHT):
                # Move to same row in right column if currently in left column
                for r_obj in rows:
                    if r_obj[0] == "pair":
                        l_cell, r_cell = r_obj[1], r_obj[2]
                        if l_cell and l_cell[1] == cursor and r_cell:
                            cursor = r_cell[1]
                            break
            elif key in (10, 13):
                chosen = items[cursor]
                pdf_target = Path(chosen["pdf_path"]) if chosen.get("pdf_path") else _find_best_pdf(
                    chosen.get("title", ""), chosen.get("subject", ""), None, None
                )
                pg_target = int(chosen.get("page") or 1)
                if pdf_target and pdf_target.exists():
                    try:
                        from pdf_launcher import open_pdf_page
                        open_pdf_page(str(pdf_target), max(1, pg_target))
                        status_msg = f"Opened {pdf_target.name} p.{max(1, pg_target)}"
                        continue
                    except Exception as exc:
                        status_msg = f"Launcher error: {exc}"
                        continue
                status_msg = f"No PDF matched for: {chosen.get('title')}"

    curses.wrapper(_curses_ui)


def _call_action(fn, db_path: Path, subject: str, books_dir=None) -> None:
    if not callable(fn):
        sys.stdout.write("\n  Feature module/function not found in menu.py.\n")
        sys.stdout.flush()
        try:
            input("  Press Enter to continue...")
        except (EOFError, KeyboardInterrupt):
            pass
        return

    subj_arg = None if subject == "All" else subject
    attempt_kwargs = [
        {"db_path": db_path, "subject": subject, "books_dir": books_dir},
        {"db_path": db_path, "subject": subj_arg, "books_dir": books_dir},
        {"db_path": db_path, "subject": subject},
        {"db_path": db_path, "subject": subj_arg},
        {"db_path": db_path, "default_subject": subject},
        {"db_path": db_path},
    ]
    for kw in attempt_kwargs:
        filtered_kw = {k: v for k, v in kw.items() if v is not None or k == "subject"}
        try:
            fn(**filtered_kw)
            return
        except TypeError:
            continue

    try:
        fn(db_path)
    except Exception as exc:
        sys.stdout.write(f"\n  Action error: {exc}\n")
        sys.stdout.flush()
        try:
            input("  Press Enter to continue...")
        except (EOFError, KeyboardInterrupt):
            pass


def run_menu(
    db_path: Path = DEFAULT_DB_PATH,
    books_dir: Path | None = None,
    initial_subject: str | None = None,
) -> str | None:
    db_path = Path(db_path)
    active_subject = initial_subject if (initial_subject and initial_subject.strip()) else "All"

    for _fn_target in (
        "_launch_doubt_solver",
        "_prompt_direct_topic",
        "_browse_chapters",
        "doubt_solver",
        "direct_topic_search",
        "browse_chapters",
    ):
        if callable(globals().get(_fn_target)) and "_wrap_input_with_offline_accuracy" in globals():
            _wrap_input_with_offline_accuracy(_fn_target)

    while True:
        browse_lbl = "Browse All Chapters" if active_subject == "All" else f"Browse {active_subject} Chapters"
        hub_items = [
            f"Subject: {active_subject}  [Change]",
            f"NCERT Doubt Solver ({active_subject})",
            f"Direct Topic & Formula Search ({active_subject})",
            browse_lbl,
        ]

        choice = _select_from_list(
            title="GYAN YANTRA — MAIN HUB",
            subtitle=f"Class 11 PCM   •   Offline Mode   •   Subject: {active_subject}   •   DB: {db_path.name}",
            labels=hub_items,
            footer_hint="[1-4] Quick Open   [j/k or ↑/↓] Move   [Enter] Open   [q] Exit",
        )

        if choice is None:
            sys.stdout.write("\x1b[2J\x1b[H")
            sys.stdout.flush()
            return None

        if choice == 0:
            subj_fn = globals().get("_list_subjects") or globals().get("list_subjects")
            loaded_subjs = []
            if callable(subj_fn):
                try:
                    loaded_subjs = [str(s) for s in subj_fn(db_path) if s and str(s).lower() != "all"]
                except Exception:
                    loaded_subjs = []
            opts = ["All"] + (loaded_subjs if loaded_subjs else ["Physics", "Chemistry", "Mathematics"])
            s_idx = _select_from_list(
                title="SELECT SUBJECT",
                subtitle=f"Current: {active_subject}",
                labels=opts,
                footer_hint="[1-4] Quick Pick   [j/k or ↑/↓] Move   [Enter] Confirm   [q] Back",
            )
            if s_idx is not None:
                active_subject = opts[s_idx]
        elif choice == 1:
            fn = globals().get("_launch_doubt_solver") or globals().get("doubt_solver")
            _call_action(fn, db_path, active_subject, books_dir=books_dir)
        elif choice == 2:
            fn = globals().get("_prompt_direct_topic") or globals().get("direct_topic_search") or globals().get("_offline_topic_and_formula_search")
            _call_action(fn, db_path, active_subject, books_dir=books_dir)
        elif choice == 3:
            fn = globals().get("_browse_chapters") or globals().get("browse_chapters") or globals().get("_offline_browse_chapters")
            _call_action(fn, db_path, active_subject, books_dir=books_dir)


def run_yazi_menu(
    db_path: Path = DEFAULT_DB_PATH,
    books_dir: Path | None = None,
    initial_subject: str | None = None,
) -> str | None:
    return run_menu(db_path=db_path, books_dir=books_dir, initial_subject=initial_subject)


if __name__ == "__main__":
    try:
        arg_db = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(DEFAULT_DB_PATH)
        run_menu(arg_db)
    except KeyboardInterrupt:
        sys.stdout.write("\n")
        sys.stdout.flush()

