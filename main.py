from __future__ import annotations

import argparse
import difflib
import re
import shutil
import sqlite3
import sys
import textwrap
from pathlib import Path
from typing import Any

from menu import run_yazi_menu
from search_engine import DEFAULT_DB_PATH
from solver import format_pdf_display_name, solve_doubt
from viewer import DEFAULT_BOOKS_DIR, ViewerError, open_pdf_page


class Colors:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled

    def _w(self, code: str, text: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self._w("1", text)

    def dim(self, text: str) -> str:
        return self._w("2", text)

    def cyan(self, text: str) -> str:
        return self._w("36", text)

    def green(self, text: str) -> str:
        return self._w("32", text)

    def yellow(self, text: str) -> str:
        return self._w("33", text)

    def red(self, text: str) -> str:
        return self._w("31", text)


def _clear_screen() -> None:
    if sys.stdout.isatty():
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()


def _norm_subj_name(raw: str | None) -> str:
    if not raw:
        return "All"
    s = re.sub(r"[^a-z0-9]+", " ", str(raw).strip().lower()).strip()
    if not s or s in ("all", "any", "*"):
        return "All"
    tok = s.split()[0]
    if tok.startswith(("chem", "kech", "lech")):
        return "Chemistry"
    if tok.startswith(("phys", "keph", "leph")):
        return "Physics"
    if tok.startswith(("math", "kemh", "lemh")):
        return "Maths"
    if tok.startswith(("bio", "kebo", "lebo")):
        return "Biology"
    return str(raw).strip().title()


def _normalize_subject_fuzzy(raw: str | None) -> str:
    if not raw:
        return "All"
    cleaned = re.sub(r"[^a-z0-9]+", " ", str(raw).strip().lower()).strip()
    if not cleaned or cleaned in ("all", "any", "everything", "*"):
        return "All"
    for prefix in ("switch to ", "switch ", "change subject to ", "change to ", "change ", "subject ", "subj "):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()

    first = cleaned.split()[0]
    if first.startswith(("chem", "kech", "lech")):
        return "Chemistry"
    if first.startswith(("phys", "keph", "leph")):
        return "Physics"
    if first.startswith(("math", "kemh", "lemh")):
        return "Maths"
    if first.startswith(("bio", "kebo", "lebo")):
        return "Biology"

    candidates = {
        "chemistry": "Chemistry",
        "physics": "Physics",
        "mathematics": "Maths",
        "maths": "Maths",
        "biology": "Biology",
        "all": "All",
    }
    match = difflib.get_close_matches(first, list(candidates.keys()), n=1, cutoff=0.55)
    if match:
        return candidates[match[0]]
    return str(raw).strip().title()


def _center_plain(txt: str, cols: int) -> str:
    if len(txt) >= cols:
        return txt
    return (" " * ((cols - len(txt)) // 2)) + txt


def _print_banner(c: Colors, subject: str | None, db_path: Path, auto_open: bool) -> None:
    cols = shutil.get_terminal_size((96, 28)).columns

    block_art = [
        "███╗   ██╗ ██████╗███████╗██████╗ ████████╗     ██████╗  ██████╗ ██╗   ██╗██████╗ ████████╗",
        "████╗  ██║██╔════╝██╔════╝██╔══██╗╚══██╔══╝     ██╔══██╗██╔═══██╗██║   ██║██╔══██╗╚══██╔══╝",
        "██╔██╗ ██║██║     █████╗  ██████╔╝   ██║        ██║  ██║██║   ██║██║   ██║██████╔╝   ██║   ",
        "██║╚██╗██║██║     ██╔══╝  ██╔══██╗   ██║        ██║  ██║██║   ██║██║   ██║██╔══██╗   ██║   ",
        "██║ ╚████║╚██████╗███████╗██║  ██║   ██║        ██████╔╝╚██████╔╝╚██████╔╝██████╔╝   ██║   ",
        "╚═╝  ╚═══╝ ╚═════╝╚══════╝╚═╝  ╚═╝   ╚═╝        ╚═════╝  ╚═════╝  ╚═════╝ ╚═════╝    ╚═╝   ",
    ]

    ascii_fallback = [
        r" _   _  ____ _____ ____  _____     ____   ___  _   _ ____ _____ ",
        r"| \ | |/ ___| ____|  _ \|_   _|   |  _ \ / _ \| | | | __ )_   _|",
        r"|  \| | |   |  _| | |_) | | |     | | | | | | | | | |  _ \ | |  ",
        r"| |\  | |___| |___|  _ <  | |     | |_| | |_| | |_| | |_) || |  ",
        r"|_| \_|____|_____|_| \_\ |_|     |____/ \___/ \___/|____/ |_|  ",
    ]

    art_to_use = block_art if len(block_art[0]) + 4 <= cols else ascii_fallback

    print()
    for line in art_to_use:
        print(c.bold(c.cyan(_center_plain(line, cols))))

    sub_plain = "Offline NCERT Doubt Solver & Formula Finder  [Class 11 Exhibition]"
    pad_sub = " " * max(0, (cols - len(sub_plain)) // 2)
    print(pad_sub + c.bold("Offline NCERT Doubt Solver & Formula Finder  ") + c.dim("[Class 11 Exhibition]"))

    subj_label = subject or "All PCM"
    auto_label = "ON" if auto_open else "OFF"
    meta_plain = f"DB: {db_path.name}   |   Subject: {subj_label}   |   Auto-Open: {auto_label}"
    print(c.dim(_center_plain(meta_plain, cols)))

    div_len = min(78, max(24, cols - 6))
    div_line = "═" * div_len if cols >= 32 else "-" * div_len
    print(c.cyan(_center_plain(div_line, cols)))

    cmd_plain = "Commands:  :open <n>   |   :s <Subj|all>   |   :books   |   :clear   |   :q"
    pad_cmd = " " * max(0, (cols - len(cmd_plain)) // 2)
    print(
        pad_cmd
        + c.dim("Commands:  ")
        + c.bold(c.cyan(":open <n>")) + c.dim("   |   ")
        + c.bold(c.cyan(":s <Subj|all>")) + c.dim("   |   ")
        + c.bold(c.cyan(":books")) + c.dim("   |   ")
        + c.bold(c.cyan(":clear")) + c.dim("   |   ")
        + c.bold(c.cyan(":q"))
    )
    print()


def _print_books_summary(db_path: Path, c: Colors) -> None:
    if not db_path.exists():
        print(c.red(f"[error] Database '{db_path}' not found. Run indexer.py first."))
        return
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT subject, book_name, pdf_filename, COUNT(*) FROM pages GROUP BY subject, book_name, pdf_filename ORDER BY subject, book_name, pdf_filename"
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        print(c.yellow("[info] No indexed pages found. Run indexer.py first."))
        return
    print("\n" + c.bold("Indexed NCERT Books:"))
    for subj, book, fname, cnt in rows:
        print(f"  • [{c.green(subj)}] {book} — {c.cyan(fname)} ({cnt} pages)")


def _open_result_in_viewer(pdf_filename: str, page_num: int, books_dir: Path, c: Colors) -> None:
    try:
        proc = open_pdf_page(
            pdf_filename=pdf_filename,
            page_num=int(page_num),
            books_dir=books_dir,
            split_horizontal=True,
        )
        print(c.green(f"[viewer] {pdf_filename} p.{page_num} (PID {proc.pid})"))
    except ViewerError as exc:
        print(c.red(f"[viewer error] {exc}"))


def _print_solution(result: dict[str, Any], c: Colors) -> None:
    cols = shutil.get_terminal_size((92, 28)).columns
    rule_w = min(84, max(36, cols - 4))
    wrap_w = max(40, rule_w - 4)

    print("\n" + c.cyan("═" * rule_w))
    if not result.get("found"):
        print(c.yellow(result.get("summary", "No match found.")))
        print(c.cyan("═" * rule_w))
        return

    print(c.bold(c.cyan("  Summary")))
    print(textwrap.fill(result["summary"], width=wrap_w, initial_indent="    ", subsequent_indent="    "))

    if result.get("formulas"):
        print("\n" + c.bold(c.green("  Key Formulas / Equations")))
        for line in result["formulas"]:
            w = textwrap.fill(str(line), width=max(36, wrap_w - 2), initial_indent="      ", subsequent_indent="      ")
            print(c.green("    •") + w[5:])

    refs = result.get("references", [])
    if refs:
        print("\n" + c.bold(c.yellow("  Matched Pages (:open <num>)")))
        for idx, ref in enumerate(refs, start=1):
            raw_pdf = ref.get("pdf_filename") or ref.get("filename") or ref.get("pdf") or ""
            raw_book = ref.get("book_name") or ""
            disp_pdf = format_pdf_display_name(raw_pdf, raw_book)
            pg = str(ref.get("page_num", 1))
            subj = str(ref.get("subject") or "")
            meta_tag = f" ({subj} / {raw_book})" if subj and raw_book else (f" ({subj})" if subj else "")
            print(f"    {c.bold(c.cyan(f'[{idx}]'))} {c.bold(disp_pdf)} {c.green('p.' + pg)}{c.dim(meta_tag)}")
            if ref.get("snippet"):
                print(
                    c.dim(
                        textwrap.fill(
                            str(ref["snippet"]),
                            width=max(36, wrap_w - 4),
                            initial_indent="        ",
                            subsequent_indent="        ",
                        )
                    )
                )
    print(c.cyan("═" * rule_w))


def run_cli(
    db_path: Path = DEFAULT_DB_PATH,
    books_dir: Path = DEFAULT_BOOKS_DIR,
    default_subject: str | None = None,
    auto_open: bool = True,
    limit: int = 3,
    no_color: bool = False,
) -> None:
    c = Colors(enabled=not no_color)
    active_subject: str | None = default_subject
    last_refs: list[dict[str, Any]] = []

    _clear_screen()
    if not db_path.exists():
        print(c.yellow(f"[warning] '{db_path}' not found. Run ./venv/bin/python indexer.py first."))
    _print_banner(c, active_subject, db_path, auto_open)

    while True:
        subj_label = active_subject if active_subject else "All"
        try:
            raw = input(f"\n{c.bold(c.cyan('NCERT'))} [{c.yellow(subj_label)}]> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if not raw:
            continue

        lower = raw.lower()
        if lower in {":q", ":quit", "exit", "quit"}:
            print("Exiting.")
            break

        if lower in {":menu", "m"}:
            picked = run_yazi_menu(db_path=db_path, books_dir=books_dir, initial_subject=active_subject)
            _clear_screen()
            _print_banner(c, active_subject, db_path, auto_open)
            if picked and picked.get("action") == "doubt":
                q_text = picked["question"]
                active_subject = picked.get("subject") or active_subject
                try:
                    result = solve_doubt(question=q_text, subject=active_subject, limit=limit, db_path=str(db_path))
                except (FileNotFoundError, sqlite3.Error) as exc:
                    print(c.red(f"[error] {exc}"))
                    continue
                last_refs = result.get("references", [])
                _print_solution(result, c)
                primary = result.get("primary_source")
                if auto_open and primary:
                    _open_result_in_viewer(primary["pdf_filename"], primary["page_num"], books_dir, c)
            continue

        if lower in {":clear", "clear"}:
            _clear_screen()
            _print_banner(c, active_subject, db_path, auto_open)
            continue

        if lower in {":h", ":help", "help"}:
            _print_banner(c, active_subject, db_path, auto_open)
            continue

        if lower in {":books", ":ls"}:
            _print_books_summary(db_path, c)
            continue

        if lower.startswith(":s"):
            parts = raw.split(maxsplit=1)
            if len(parts) == 1 or parts[1].strip().lower() in {"all", "clear", "none", "*"}:
                active_subject = None
                print(c.yellow("[filter] All subjects."))
            else:
                chosen_subj = _norm_subj_name(_normalize_subject_fuzzy(parts[1].strip()))
                active_subject = None if chosen_subj.lower() == "all" else chosen_subj
                print(c.green(f"[filter] Subject: {active_subject or 'All'}"))
            continue

        if lower.startswith(":open"):
            parts = raw.split()
            if len(parts) != 2 or not parts[1].isdigit():
                print(c.yellow("[usage] :open <num>"))
                continue
            idx = int(parts[1])
            if not last_refs:
                print(c.yellow("[info] Run a query first."))
                continue
            if 1 <= idx <= len(last_refs):
                chosen = last_refs[idx - 1]
                _open_result_in_viewer(chosen["pdf_filename"], chosen["page_num"], books_dir, c)
            else:
                print(c.yellow(f"[info] Choose 1..{len(last_refs)}."))
            continue

        try:
            result = solve_doubt(question=raw, subject=active_subject, limit=limit, db_path=str(db_path))
        except FileNotFoundError:
            print(c.red(f"[error] DB not found at '{db_path}'."))
            continue
        except sqlite3.Error as exc:
            print(c.red(f"[db error] {exc}"))
            continue

        last_refs = result.get("references", [])
        _print_solution(result, c)
        primary = result.get("primary_source")
        if auto_open and primary:
            _open_result_in_viewer(primary["pdf_filename"], primary["page_num"], books_dir, c)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Offline NCERT Doubt Solver & Formula Finder")
    p.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    p.add_argument("--books-dir", type=Path, default=DEFAULT_BOOKS_DIR)
    p.add_argument("--subject", type=str, default=None)
    p.add_argument("--no-auto-open", action="store_true")
    p.add_argument("--no-color", action="store_true")
    p.add_argument("--limit", type=int, default=3)
    p.add_argument("--menu", action="store_true", help="Launch Yazi-style subject/chapter menu immediately")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    try:
        if args.menu:
            _clear_screen()
            picked = run_yazi_menu(args.db_path, args.books_dir, args.subject)
            if picked and picked.get("action") == "doubt":
                res = solve_doubt(
                    picked["question"],
                    subject=picked.get("subject") or args.subject,
                    limit=args.limit,
                    db_path=str(args.db_path),
                )
                _print_solution(res, Colors(enabled=not args.no_color))
                if not args.no_auto_open and res.get("primary_source"):
                    _open_result_in_viewer(
                        res["primary_source"]["pdf_filename"],
                        res["primary_source"]["page_num"],
                        args.books_dir,
                        Colors(enabled=not args.no_color),
                    )
        run_cli(
            args.db_path,
            args.books_dir,
            args.subject,
            not args.no_auto_open,
            args.limit,
            args.no_color,
        )
    except Exception as exc:
        print(f"[fatal] {exc}")
        sys.exit(1)
