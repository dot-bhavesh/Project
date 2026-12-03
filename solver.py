

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from search_engine import DEFAULT_DB_PATH, _extract_meaningful_tokens, normalize_typos, search_ncert

def _gyan_center(text: str, width: int | None = None) -> str:
    import shutil
    cols = width or shutil.get_terminal_size((88, 24)).columns
    lines_out = []
    for ln in str(text).splitlines():
        if len(ln) >= cols:
            lines_out.append(ln)
        else:
            pad = max(0, (cols - len(ln)) // 2)
            lines_out.append((" " * pad) + ln)
    print(_gyan_center(NCERT_DOUBT_BANNER.strip('\n')))
    return "\n".join(lines_out)

NCERT_DOUBT_BANNER = """\
 _   _  ____ _____ ____  _____     ____   ___  _   _ ____ _____ 
| \ | |/ ___| ____|  _ \|_   _|   |  _ \ / _ \| | | | __ )_   _|
|  \| | |   |  _| | |_) | | |     | | | | | | | | | |  _ \ | |  
| |\  | |___| |___|  _ <  | |     | |_| | |_| | |_| | |_) || |  
|_| \_|\____|_____|_| \_\ |_|     |____/ \___/ \___/|____/ |_|  
"""


def _clean_ncert_text(raw: str) -> str:
    if not raw:
        return ""
    txt = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Fix common PDF ligatures / superscripts / spacing artifacts
    txt = txt.replace("ﬁ", "fi").replace("ﬂ", "fl")
    txt = re.sub(r"[ \t]+", " ", txt)
    return txt.strip()


def _is_exercise_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    # Exercise problem numbers like "6.6 ", "6.10 ", "Exercises", "NCERT Exercises"
    if re.match(r"^(?:\d+\.\d+|Exercises?\b|Additional Exercises?\b)", s, flags=re.I):
        return True
    if "for the given equilibrium" in s.lower() or "at equilibrium, the partial pressure" in s.lower():
        return True
    return False


def _score_page_for_query(page_text: str, query: str, page_num: int = 1) -> float:
    low = (page_text or "").lower()
    q_low = (query or "").lower()
    terms = [
        w for w in re.findall(r"[a-z0-9]+", q_low)
        if len(w) >= 3 and w not in {"what", "why", "how", "when", "where", "which", "the", "and", "for", "with", "from", "into", "is", "are", "of", "in", "to"}
    ]
    if not terms:
        terms = [w for w in re.findall(r"[a-z0-9]+", q_low) if len(w) >= 2]

    score = 0.0
    for t in terms:
        cnt = low.count(t)
        if cnt:
            score += min(cnt, 12) * 2.5

    # Boost concept / definition language
    for cue in ("equilibrium", "dynamic", "reversible", "constant", "law of", "principle", "definition", "defined as"):
        if cue in low and cue in q_low:
            score += 4.0

    # Penalize back-of-chapter problem sets where every item is a numbered exercise
    ex_hits = len(re.findall(r"(?m)^\s*\d+\.\d+\b", page_text or ""))
    if ex_hits >= 3:
        score -= ex_hits * 3.0

    # Slight preference for earlier conceptual pages over problem sets
    if page_num and page_num > 35 and ex_hits >= 2:
        score -= 6.0

    return score


def _build_clean_summary(pages_rows: list[tuple], query: str, max_chars: int = 420) -> tuple[str, list[str]]:
    q_low = (query or "").lower()
    terms = [
        w for w in re.findall(r"[a-z0-9]+", q_low)
        if len(w) >= 3 and w not in {"what", "why", "how", "is", "are", "the", "a", "an", "of", "in", "to", "for"}
    ]

    candidate_sentences = []
    formulas = []

    for row in pages_rows:
        txt = _clean_ncert_text(row[-1] if row else "")
        if not txt:
            continue
        for raw_line in txt.splitlines():
            ln = raw_line.strip()
            if not ln or _is_exercise_line(ln):
                continue
            # Extract clean formula/equation lines without truncating mid-number
            if ("=" in ln or "⇌" in ln or "Δ" in ln or "∆" in ln) and 4 <= len(ln) <= 95:
                if not ln.endswith("?") and not re.match(r"^\d+\.\d+", ln):
                    cleaned_eq = re.sub(r"\s+", " ", ln)
                    if cleaned_eq not in formulas:
                        formulas.append(cleaned_eq)

        # Split into readable sentences
        for sent in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", txt)):
            s = sent.strip()
            if len(s) < 35 or len(s) > 220:
                continue
            if s.endswith("?"):
                continue
            if _is_exercise_line(s):
                continue
            s_low = s.lower()
            hit_count = sum(1 for t in terms if t in s_low)
            if hit_count > 0:
                bonus = 0.0
                if any(k in s_low for k in ("state in which", "rate of forward", "rate of reverse", "dynamic nature", "established", "attained", "constant")):
                    bonus += 5.0
                candidate_sentences.append((hit_count * 3.0 + bonus, s))

    candidate_sentences.sort(key=lambda x: x[0], reverse=True)
    picked = []
    total_len = 0
    for _, sent in candidate_sentences:
        if sent in picked:
            continue
        if total_len + len(sent) + 1 > max_chars and picked:
            break
        picked.append(sent)
        total_len += len(sent) + 1
        if len(picked) >= 3:
            break

    summary = " ".join(picked) if picked else "Matching NCERT pages found; open a matched page for full chapter details."
    return summary, formulas[:5]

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

def _solver_subject_matches(row_subj: str | None, target_subj: str | None) -> bool:
    if not target_subj or str(target_subj).strip().lower() in ("all", "any", ""):
        return True
    t = str(target_subj).strip().lower()
    if t.startswith(("chem", "kech", "lech")):
        t_canon = "chemistry"
    elif t.startswith(("phys", "keph", "leph")):
        t_canon = "physics"
    elif t.startswith(("math", "kemh", "lemh")):
        t_canon = "mathematics"
    elif t.startswith(("bio", "kebo", "lebo")):
        t_canon = "biology"
    else:
        t_canon = t

    r = str(row_subj or "").strip().lower().replace("_", " ")
    if not r:
        return False
    if r == t_canon or r.startswith(t_canon + " ") or t_canon in r:
        return True
    prefixes = {
        "chemistry": ("chem", "kech", "lech"),
        "physics": ("phys", "keph", "leph"),
        "maths": ("math", "kemh", "lemh"),
        "biology": ("bio", "kebo", "lebo"),
    }.get(t_canon, (t_canon,))
    return any(r.startswith(p) or f"/{p}" in r for p in prefixes)

_PUA = re.compile(r"[\uE000-\uF8FF\U000F0000-\U000FFFFD\U00100000-\U0010FFFD]")
_SENT = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[A-Za-z0-9_]+")
_EQ_PAT = re.compile(
    r"([A-Za-z][A-Za-z0-9_]*(?:\s*\([^)]+\))?\s*=\s*[^.;\n]{2,95})"
)
_FORMULA_HINTS = re.compile(
    r"(=|sin|cos|tan|cot|sec|csc|log|ln|lim|d/dt|d/dx|∫|∑|Δ|∆|\^)",
    re.I,
)
_GARBLED_EQ = re.compile(r"\b[a-z](?:\s+[a-z]){3,}\s*=")

NCERT_PDF_LABELS: dict[str, str] = {
    "keph101.pdf": "Units and Measurements",
    "keph102.pdf": "Motion in a Straight Line",
    "keph103.pdf": "Motion in a Plane",
    "keph104.pdf": "Laws of Motion",
    "keph105.pdf": "Work, Energy and Power",
    "keph106.pdf": "System of Particles and Rotational Motion",
    "keph107.pdf": "Gravitation",
    "keph201.pdf": "Mechanical Properties of Solids",
    "keph202.pdf": "Mechanical Properties of Fluids",
    "keph203.pdf": "Thermal Properties of Matter",
    "keph204.pdf": "Thermodynamics",
    "keph205.pdf": "Kinetic Theory",
    "keph206.pdf": "Oscillations",
    "keph207.pdf": "Waves",
    "keph1a1.pdf": "Appendix / Answers (Part I)",
    "keph1an.pdf": "Answers / Notes (Part I)",
    "keph1ps.pdf": "Problem Supplement / Summary",
    "kech101.pdf": "Some Basic Concepts of Chemistry",
    "kech102.pdf": "Structure of Atom",
    "kech103.pdf": "Classification of Elements and Periodicity in Properties",
    "kech104.pdf": "Chemical Bonding and Molecular Structure",
    "kech105.pdf": "Chemical Thermodynamics",
    "kech106.pdf": "Equilibrium",
    "kech201.pdf": "Redox Reactions",
    "kech202.pdf": "Organic Chemistry — Some Basic Principles and Techniques",
    "kech203.pdf": "Hydrocarbons",
    "kech1a1.pdf": "Appendix / Answers (Part I)",
    "kech1an.pdf": "Answers / Notes (Part I)",
    "kech1ps.pdf": "Problem Supplement (Part I)",
    "kech2an.pdf": "Answers / Notes (Part II)",
    "kech2ps.pdf": "Problem Supplement (Part II)",
    "keph2a1.pdf": "Appendix / Answers (Part II)",
    "keph2an.pdf": "Answers / Notes (Part II)",
    "keph2ps.pdf": "Problem Supplement (Part II)",
    "kech2a1.pdf": "Appendix / Answers (Part II)",
    "kemh101.pdf": "Sets",
    "kemh102.pdf": "Relations and Functions",
    "kemh103.pdf": "Trigonometric Functions",
    "kemh104.pdf": "Complex Numbers and Quadratic Equations",
    "kemh105.pdf": "Linear Inequalities",
    "kemh106.pdf": "Permutations and Combinations",
    "kemh107.pdf": "Binomial Theorem",
    "kemh108.pdf": "Sequences and Series",
    "kemh109.pdf": "Straight Lines",
    "kemh110.pdf": "Conic Sections",
    "kemh111.pdf": "Introduction to Three Dimensional Geometry",
    "kemh112.pdf": "Limits and Derivatives",
    "kemh113.pdf": "Statistics",
    "kemh114.pdf": "Probability",
    "kemh1a1.pdf": "Appendix / Answers (Part I)",
    "kemh1an.pdf": "Answers / Notes (Part I)",
    "kemh1ps.pdf": "Problem Supplement (Part I)",
    "kemh2a1.pdf": "Appendix / Answers (Part II)",
    "kemh2an.pdf": "Answers / Notes (Part II)",
    "kemh2ps.pdf": "Problem Supplement (Part II)",
    "leph101.pdf": "Electric Charges and Fields",
    "leph102.pdf": "Electrostatic Potential and Capacitance",
    "leph103.pdf": "Current Electricity",
    "leph104.pdf": "Moving Charges and Magnetism",
    "leph105.pdf": "Magnetism and Matter",
    "leph106.pdf": "Electromagnetic Induction",
    "leph107.pdf": "Alternating Current",
    "leph108.pdf": "Electromagnetic Waves",
    "leph201.pdf": "Ray Optics and Optical Instruments",
    "leph202.pdf": "Wave Optics",
    "leph203.pdf": "Dual Nature of Radiation and Matter",
    "leph204.pdf": "Atoms",
    "leph205.pdf": "Nuclei",
    "leph206.pdf": "Semiconductor Electronics",
    "leph1a1.pdf": "Appendix / Answers (Part I)",
    "leph1an.pdf": "Answers / Notes (Part I)",
    "leph1ps.pdf": "Problem Supplement (Part I)",
    "leph2a1.pdf": "Appendix / Answers (Part II)",
    "leph2an.pdf": "Answers / Notes (Part II)",
    "leph2ps.pdf": "Problem Supplement (Part II)",
    "lech101.pdf": "Solutions",
    "lech102.pdf": "Electrochemistry",
    "lech103.pdf": "Chemical Kinetics",
    "lech104.pdf": "The d- and f-Block Elements",
    "lech105.pdf": "Coordination Compounds",
    "lech201.pdf": "Haloalkanes and Haloarenes",
    "lech202.pdf": "Alcohols, Phenols and Ethers",
    "lech203.pdf": "Aldehydes, Ketones and Carboxylic Acids",
    "lech204.pdf": "Amines",
    "lech205.pdf": "Biomolecules",
    "lech1a1.pdf": "Appendix / Answers (Part I)",
    "lech1an.pdf": "Answers / Notes (Part I)",
    "lech1ps.pdf": "Problem Supplement (Part I)",
    "lech2a1.pdf": "Appendix / Answers (Part II)",
    "lech2an.pdf": "Answers / Notes (Part II)",
    "lech2ps.pdf": "Problem Supplement (Part II)",
    "lemh101.pdf": "Relations and Functions",
    "lemh102.pdf": "Inverse Trigonometric Functions",
    "lemh103.pdf": "Matrices",
    "lemh104.pdf": "Determinants",
    "lemh105.pdf": "Continuity and Differentiability",
    "lemh106.pdf": "Applications of Derivatives",
    "lemh201.pdf": "Integrals",
    "lemh202.pdf": "Applications of Integrals",
    "lemh203.pdf": "Differential Equations",
    "lemh204.pdf": "Vector Algebra",
    "lemh205.pdf": "Three Dimensional Geometry",
    "lemh206.pdf": "Linear Programming",
    "lemh207.pdf": "Probability",
    "lemh1a1.pdf": "Appendix / Answers (Part I)",
    "lemh1an.pdf": "Answers / Notes (Part I)",
    "lemh1ps.pdf": "Problem Supplement (Part I)",
    "lemh2a1.pdf": "Appendix / Answers (Part II)",
    "lemh2an.pdf": "Answers / Notes (Part II)",
    "lemh2ps.pdf": "Problem Supplement (Part II)",
}


def format_pdf_display_name(pdf_filename: str | None, fallback_title: str = "") -> str:
    raw = (pdf_filename or "").strip()
    base = Path(raw).name.lower() if raw else ""
    if base in NCERT_PDF_LABELS:
        return NCERT_PDF_LABELS[base]
    if fallback_title and fallback_title.strip():
        return fallback_title.strip()
    if not raw:
        return "NCERT Chapter"
    stem = Path(base).stem
    stem = re.sub(r"[_-]+", " ", stem).strip()
    return stem.title() if stem else raw


def clean_ncert_text(text: str) -> str:
    if not text:
        return ""
    s = _PUA.sub(" ", text)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"\s*/\s*", " / ", s)
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)
    s = re.sub(r"\s+:", ":", s)
    return s.strip()


def _clean_snippet(snip: str) -> str:
    s = clean_ncert_text(snip or "")
    s = s.replace("[", "").replace("]", "")
    s = re.sub(r"\s*\.\.\.\s*", " … ", s)
    return s.strip(" …")


def _search_any_keyword(query: str, subject: str | None, limit: int, db_path: str) -> list[dict[str, Any]]:
    if limit <= 0 or not os.path.exists(db_path):
        return []
    toks = _extract_meaningful_tokens(query)
    if not toks:
        return []
    or_expr = " OR ".join(f'"{t}"' for t in toks)
    sql = (
        "SELECT subject, book_name, pdf_filename, page_num, "
        "snippet(pages, 4, '', '', '...', 16) AS snippet, content AS full_content "
        "FROM pages WHERE pages MATCH ?"
    )
    params: list[Any] = [or_expr]
    if subject and subject.strip() and subject.strip().lower() != "all":
        sql += " AND subject = ? COLLATE NOCASE"
        params.append(subject.strip())
    sql += " ORDER BY bm25(pages) ASC LIMIT ?"
    params.append(limit)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [
        {
            "subject": r["subject"],
            "book_name": r["book_name"],
            "pdf_filename": r["pdf_filename"],
            "page_num": r["page_num"],
            "snippet": r["snippet"],
            "full_content": r["full_content"],
        }
        for r in rows
    ]


def _score_sentence(sent: str, qtoks: set[str], phrases: list[str], wants_formula: bool) -> int:
    low = normalize_typos(sent) if "normalize_typos" in globals() else sent.lower()
    words = {t.lower() for t in _WORD.findall(low)}
    ov = len(qtoks & words)
    phrase_hits = sum(1 for p in phrases if p in low)
    if ov == 0:
        return 0

    score = ov * 5 + phrase_hits * 5
    if "=" in sent:
        score += 3 if wants_formula else 1
    elif _FORMULA_HINTS.search(sent) and wants_formula:
        score += 2

    if any(cue in low for cue in ("defined as", "is called", "is known as", "given by", "dimensions", "formula", "law")):
        score += 2

    if _GARBLED_EQ.search(low) and "=" in low:
        score -= 6

    if len(sent) > 220:
        score -= 2
    return score


def _extract_key_sentences(text: str, query: str, max_sentences: int = 3) -> list[str]:
    cleaned = clean_ncert_text(text)
    if not cleaned:
        return []
    q_low = (query or "").lower()
    wants_formula = any(w in q_low for w in ("formula", "equation", "expression", "derive", "calculate", "value"))
    qtoks = {t.lower() for t in _extract_meaningful_tokens(query)}

    # Extract 2- and 3-word phrases from the query for general phrase matching
    qwords = [t.lower() for t in _WORD.findall(q_low) if len(t) > 1]
    phrases = [
        " ".join(qwords[i : i + n])
        for n in (3, 2)
        for i in range(max(0, len(qwords) - n + 1))
    ]

    sents = [s.strip() for s in _SENT.split(cleaned) if len(s.strip()) >= 14]
    scored: list[tuple[int, int, str]] = []
    for idx, sc in enumerate(sents):
        pts = _score_sentence(sc, qtoks, phrases, wants_formula)
        if pts > 0:
            scored.append((pts, -idx, sc))

    scored.sort(reverse=True)
    picked: list[str] = []
    for _, _, sc in scored:
        if sc not in picked:
            picked.append(sc)
        if len(picked) >= max_sentences:
            break

    return picked if picked else sents[:2]


_PROSE_WORDS_RE = re.compile(
    r"\b(where|which|when|what|is|are|the|this|that|with|from|into|given|called|known|velocity|mass|body|time|distance|height|range|angle|projectile|motion|chapter|section)\b",
    re.I,
)
_DIM_EXPR_RE = re.compile(r"\[[^\]]*[MLT][^\]]*\]")


def _looks_like_real_formula(eq: str) -> bool:
    s = sanitize_formula_display(eq) if "sanitize_formula_display" in globals() else (eq or "").strip()
    if "=" not in s or len(s) < 4 or len(s) > 75:
        return False
    lhs, rhs = s.split("=", 1)
    lhs = lhs.strip()
    rhs = rhs.strip()
    if not lhs or not rhs:
        return False
    # Reject narrative sentences disguised around '='
    if len(_PROSE_WORDS_RE.findall(lhs)) >= 1 or len(_PROSE_WORDS_RE.findall(rhs)) >= 2:
        return False
    # Must contain math operators, dimensional brackets, trig/log, or compact symbolic terms
    has_math = bool(re.search(r"[+\-*/^()\[\]0-9]|sin|cos|tan|log|lim", rhs, re.I))
    if not has_math:
        return False
    if len(rhs.split()) > 10:
        return False
    return True


def _extract_formula_lines(sentences: list[str], query: str = "", max_items: int = 3) -> list[str]:
    qtoks = {t.lower() for t in _extract_meaningful_tokens(query)}
    candidates: list[tuple[int, str]] = []
    seen: set[str] = set()

    for s in sentences:
        # Check dimensional expressions like [L T^-1] or [M L T^-2]
        for dm in _DIM_EXPR_RE.finditer(s):
            d_tok = dm.group(0).strip()
            key = re.sub(r"\s+", "", d_tok.lower())
            if key not in seen:
                seen.add(key)
                rank = 8 if "dim" in " ".join(qtoks) else 4
                candidates.append((rank, d_tok))

        for m in _EQ_PAT.finditer(s):
            eq = m.group(1).strip(" ,;:")
            if not _looks_like_real_formula(eq):
                continue
            key = re.sub(r"\s+", " ", eq.lower())
            if key in seen:
                continue
            seen.add(key)

            eq_words = {t.lower() for t in _WORD.findall(eq)}
            sent_words = {t.lower() for t in _WORD.findall(s)}
            rank = len(qtoks & eq_words) * 6 + len(qtoks & sent_words) * 2
            if _FORMULA_HINTS.search(eq):
                rank += 2
            candidates.append((rank, eq))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return [eq for _, eq in candidates[:max_items]]

def solve_doubt(
    question: str,
    subject: str | None = None,
    limit: int = 3,
    db_path: str = str(DEFAULT_DB_PATH),
) -> dict[str, Any]:
    q = (question or "").strip()
    if not q:
        return {
            "question": question,
            "found": False,
            "summary": "Please enter a topic, formula, or doubt.",
            "formulas": [],
            "primary_source": None,
            "references": [],
        }

    matches = search_ncert(query=q, subject=subject, limit=limit, db_path=db_path)
    if not matches:
        matches = _search_any_keyword(query=q, subject=subject, limit=limit, db_path=db_path)

    if not matches:
        return {
            "question": q,
            "found": False,
            "summary": f"No matching NCERT pages found for '{q}'.",
            "formulas": [],
            "primary_source": None,
            "references": [],
        }

    refs: list[dict[str, Any]] = []
    all_ks: list[str] = []
    for m in matches:
        cf = clean_ncert_text(m.get("full_content", ""))
        cs = _clean_snippet(m.get("snippet", ""))
        ks_list = _extract_key_sentences(cf, q, max_sentences=2)
        for ks in ks_list:
            if ks not in all_ks:
                all_ks.append(ks)
        refs.append(
            {
                "subject": m["subject"],
                "book_name": m["book_name"],
                "pdf_filename": m["pdf_filename"],
                "display_name": format_pdf_display_name(m["pdf_filename"], m.get("book_name") or ""),
                "page_num": m["page_num"],
                "snippet": cs,
                "key_points": ks_list,
            }
        )

    top_points = refs[0]["key_points"] if refs and refs[0]["key_points"] else all_ks[:2]
    summary = "\n  ".join(top_points[:2]) if top_points else refs[0]["snippet"]
    formulas = _extract_formula_lines(all_ks, query=q, max_items=3)
    refs = _u_supplement_refs(refs, q, subject, db_path, limit=limit)
    top = refs[0] if refs else None
    summary = _u_build_summary(q, refs, all_ks, db_path)
    formulas = _u_extract_formulas(q, refs, db_path, formulas)
    if "Open the top matched NCERT chapter page" in summary:
        _on_sum, _on_forms = _u_online_fallback(q, subject)
        if _on_sum:
            summary = _on_sum
        if _on_forms and not formulas:
            formulas = _on_forms
    _q_core = [w for w in re.findall(r'[a-z0-9]+', (q or '').lower()) if len(w) >= 3 and w not in _STOP_WORDS]
    _sum_low = (summary or '').lower()
    _has_core = any(w in _sum_low for w in _q_core) if _q_core else True
    if ('Open the top matched NCERT chapter page' in summary) or (not _has_core and len(summary or '') < 260):
        _on_sum, _on_forms = _u_online_fallback(q, subject)
        if _on_sum:
            summary = _on_sum
        if _on_forms and not formulas:
            formulas = _ps_clean_formulas(_on_forms)
    formulas = _ps_clean_formulas(formulas)
    _g_sum, _g_forms = _gold_lookup(q, subject)
    if _g_sum:
        summary = _g_sum
    if _g_forms:
        formulas = _g_forms
    return {
        "question": q,
        "found": True,
        "summary": summary,
        "formulas": formulas,
        "primary_source": {
            "subject": top["subject"],
            "book_name": top["book_name"],
            "pdf_filename": top["pdf_filename"],
            "display_name": top["display_name"],
            "page_num": top["page_num"],
        },
        "references": refs,
    }






# --- ROCK_SOLID_CONCEPT_SOLVER ---
_STOP_WORDS = {
    "what", "is", "are", "was", "were", "the", "a", "an", "of", "in", "to",
    "for", "on", "at", "by", "with", "from", "into", "onto", "upon", "how",
    "why", "when", "where", "which", "who", "whom", "whose", "explain",
    "define", "state", "describe", "give", "find", "calculate", "derive",
    "write", "differentiate", "distinguish", "between", "me", "please",
}

_DEF_CUES = (
    "is defined as", "defined as", "refers to", "is called", "known as",
    "is a state", "is the process", "is the rate", "is the ratio",
    "is the property", "states that", "law of", "principle of",
    "occurs when", "takes place when", "means that",
)


def _u_tokens(query: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", (query or "").lower())
    out = [t for t in toks if len(t) >= 2 and t not in _STOP_WORDS]
    return out or [t for t in toks if len(t) >= 2]


def _u_has_garble(text: str) -> bool:
    if not text:
        return True
    if re.search(r"[◆■●▶►▪▫✦✧]", text):
        return True
    # Detect mid-word camelCase glitches like "haYe" or "inFluded"
    if re.search(r"[a-z][A-Z][a-z]", text):
        return True
    return False


def _u_is_exercise(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    low = t.lower()
    if re.search(r"\b(?:ncert\s+)?(?:additional\s+)?exercises?\b", low[:140]):
        return True
    if len(re.findall(r"(?m)^\s*\d+\.\d+\b", t)) >= 2:
        return True
    if any(p in low for p in (
        "for the given ",
        "at equilibrium, the partial pressure",
        "what is the equilibrium concentration",
        "calculate the ",
        "find the value of",
    )):
        return True
    return False


def _u_score_page(text: str, page_num: int, query: str) -> float:
    low = (text or "").lower()
    q_low = (query or "").lower()
    toks = _u_tokens(query)
    if not low.strip():
        return -50.0

    score = 0.0
    for tok in toks:
        cnt = low.count(tok)
        if cnt:
            score += min(cnt, 10) * 4.0
        else:
            # Penalize missing core topic tokens on concept queries
            if len(tok) >= 4:
                score -= 6.0

    clean_q = re.sub(r"^\s*(?:what\s+is|define|explain|meaning\s+of|how\s+does)\s+", "", q_low).strip(" ?.")
    if len(clean_q) >= 3 and clean_q in low:
        score += 12.0

    if "inertia" in q_low and "laws of motion" in low:
        score += 15.0

    if re.match(r"^\s*(?:what\s+is|define|explain|meaning\s+of|state|how)\b", q_low):
        for cue in _DEF_CUES:
            if cue in low:
                score += 4.5

    try:
        pg = int(page_num or 1)
        if pg <= 15:
            score += 4.0
        elif pg >= 38:
            score -= 8.0
    except Exception:
        pass

    if _u_is_exercise(text):
        score -= 18.0

    return score


def _u_get_page_text(db_path: str, pdf_filename: str, page_num) -> str:
    import sqlite3
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT content FROM pages WHERE page_num = ? AND (? = '' OR pdf_filename LIKE ?) LIMIT 1",
                (page_num, pdf_filename or "", f"%{pdf_filename or ''}%"),
            ).fetchone()
            return str(row[0]) if row and row[0] else ""
        finally:
            conn.close()
    except Exception:
        return ""


def _u_supplement_refs(refs: list[dict], question: str, subject: str | None, db_path: str, limit: int = 3) -> list[dict]:
    import sqlite3
    toks = _u_tokens(question)
    if not toks:
        return refs

    seen = {(str(r.get("pdf_filename") or ""), int(r.get("page_num") or 0)) for r in (refs or [])}
    pool: list[dict] = []

    for r in (refs or []):
        rc = dict(r)
        full_t = _u_get_page_text(db_path, str(rc.get("pdf_filename") or ""), rc.get("page_num"))
        blob = " ".join([full_t, str(rc.get("snippet") or ""), " ".join(str(x) for x in (rc.get("key_points") or []))])
        rc["_score"] = _u_score_page(blob, int(rc.get("page_num") or 1), question)
        rc["_full"] = full_t
        pool.append(rc)

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            cols = [c[1] for c in conn.execute("PRAGMA table_info(pages)").fetchall()]
            if cols:
                search_toks = sorted(toks, key=len, reverse=True)[:3]
                clauses = " OR ".join(["LOWER(content) LIKE ?" for _ in search_toks])
                params: list = [f"%{t}%" for t in search_toks]
                sql = f"SELECT * FROM pages WHERE ({clauses})"
                if subject and "subject" in cols and subject.strip().lower() not in {"all", ""}:
                    sql += " AND LOWER(subject) = LOWER(?)"
                    params.append(subject.strip())
                sql += " LIMIT 120"

                for row in conn.execute(sql, params).fetchall():
                    txt = str(row["content"] if "content" in row.keys() else "")
                    pg = int(row["page_num"] if "page_num" in row.keys() and row["page_num"] is not None else 1)
                    pdf_f = str(row["pdf_filename"] if "pdf_filename" in row.keys() else "")
                    book_n = str(row["book_name"] if "book_name" in row.keys() else "")
                    subj_n = str(row["subject"] if "subject" in row.keys() else (subject or ""))
                    if (pdf_f, pg) in seen or _u_is_exercise(txt):
                        continue
                    sc = _u_score_page(txt, pg, question)
                    if sc > 0:
                        norm_txt = re.sub(r"\s+", " ", txt).strip()
                        pool.append({
                            "_score": sc,
                            "_full": norm_txt,
                            "subject": subj_n,
                            "book_name": book_n,
                            "pdf_filename": pdf_f,
                            "display_name": format_pdf_display_name(pdf_f, book_n) if "format_pdf_display_name" in globals() else pdf_f,
                            "page_num": pg,
                            "snippet": norm_txt[:220],
                            "key_points": [norm_txt[:360]],
                        })
                        seen.add((pdf_f, pg))
        finally:
            conn.close()
    except Exception:
        pass

    pool.sort(key=lambda x: x.get("_score", 0.0), reverse=True)
    non_ex = [x for x in pool if not _u_is_exercise(str(x.get("_full") or x.get("snippet") or ""))]
    chosen = non_ex if len(non_ex) >= min(limit, len(pool)) else pool
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in chosen[:limit]]


def _u_build_summary(question: str, refs: list[dict], all_ks: list[str], db_path: str) -> str:
    toks = _u_tokens(question)
    q_low = (question or "").lower()
    is_concept_q = bool(re.match(r"^\s*(?:what\s+is|define|explain|meaning\s+of|state|how\s+does|why\s+does)\b", q_low))
    is_def_q = bool(re.match(r"^\s*(?:what\s+is|define)\b", q_low))

    texts: list[str] = []
    for r in (refs or [])[:2]:
        pg_txt = _u_get_page_text(db_path, str(r.get("pdf_filename") or ""), r.get("page_num"))
        if pg_txt:
            texts.append(pg_txt)
        for kp in (r.get("key_points") or []):
            if kp:
                texts.append(str(kp))
        if r.get("snippet"):
            texts.append(str(r["snippet"]))
    texts.extend(all_ks or [])

    scored: list[tuple[float, str]] = []
    for raw in texts:
        norm = re.sub(r"\s+", " ", str(raw or "")).strip()
        if not norm or _u_is_exercise(norm):
            continue
        for sent in re.split(r"(?<=[.!?])\s+", norm):
            s = re.sub(r"^(?:Definition|Theorem|Example|Note)\s+\d+\s+", "", sent.strip(), flags=re.I).strip()
            if len(s) < 28 or len(s) > 220:
                continue
            if s.endswith("?") or re.match(r"^\d+\.\d+", s) or _u_has_garble(s):
                continue
            low = s.lower()
            if any(skip in low for skip in ("fig.", "table ", "ncert exercise", "for the given")):
                continue
            hits = sum(1 for t in toks if t in low)
            if hits == 0 and not is_concept_q:
                continue
            if is_def_q and re.match(r"^(?:It|This|That|They|These|Those)\s+(?:is|are|was|were)\b", s) and hits == 0:
                continue
            bonus = 5.0 if any(cue in low for cue in _DEF_CUES) else 0.0
            if any(t in low for t in toks if len(t) >= 4):
                bonus += 2.5
            scored.append((hits * 3.5 + bonus, s))

    scored.sort(key=lambda x: x[0], reverse=True)
    picked: list[str] = []
    for _, s in scored:
        if s not in picked:
            picked.append(s)
        if len(picked) >= 2:
            break

    if picked:
        return "\n  ".join(picked)
    return "Open the top matched NCERT chapter page for the complete concept explanation and derivations."


def _u_extract_formulas(question: str, refs: list[dict], db_path: str, old_formulas: list[str]) -> list[str]:
    out: list[str] = []
    for f in (old_formulas or []):
        fs = re.sub(r"\s+", " ", str(f or "")).strip(" .;,:")
        if 5 <= len(fs) <= 75 and not fs.endswith("?") and not _u_has_garble(fs) and not re.fullmatch(r"[A-Za-z0-9_]+\s*=\s*\d+", fs):
            if fs not in out:
                out.append(fs)

    for r in (refs or [])[:2]:
        pg_txt = _u_get_page_text(db_path, str(r.get("pdf_filename") or ""), r.get("page_num"))
        if not pg_txt:
            continue
        for raw_ln in pg_txt.splitlines():
            ln = re.sub(r"\s+", " ", raw_ln).strip(" .;,:")
            if 5 <= len(ln) <= 75 and not ln.endswith("?") and not re.match(r"^\d+\.\d+", ln) and not _u_has_garble(ln):
                if re.search(r"(?:=|≈|⇌|→)", ln) and not re.search(r"(?:=|≈|⇌|→)\s*$", ln):
                    if not re.fullmatch(r"[A-Za-z0-9_]+\s*=\s*\d+", ln) and ln not in out:
                        out.append(ln)
                        if len(out) >= 3:
                            return out
    return out[:3]


# --- ONLINE_SEARCH_FALLBACK ---
def _u_online_fallback(question: str, subject: str | None = None) -> tuple[str | None, list[str]]:
    import json
    cache_path = Path(__file__).resolve().parent / "pcm_wiki_cache.json"
    if cache_path.exists():
        try:
            cache_data = json.loads(cache_path.read_text(encoding="utf-8"))
            q_low = (question or "").lower()
            topic_clean = re.sub(r"^\s*(?:what\s+is|define|explain|meaning\s+of|state)\s+", "", q_low).strip(" ?.")
            subj_keys = [subject.strip()] if subject and subject.strip() in cache_data else list(cache_data.keys())
            for sk in subj_keys:
                for k, val in (cache_data.get(sk) or {}).items():
                    if k and (k in topic_clean or topic_clean in k or any(w in k for w in topic_clean.split() if len(w) >= 4)):
                        if val:
                            return str(val), []
        except Exception:
            pass
    import json
    import urllib.parse
    import urllib.request

    q = (question or "").strip()
    if not q:
        return None, []

    subj_hint = f" {subject.strip()}" if subject and subject.strip().lower() not in {"", "all"} else ""
    query_str = f"{q}{subj_hint} NCERT".strip()
    headers = {"User-Agent": "GyanYantra-NCERT-Solver/1.0 (Linux)"}

    def _fetch_json(url: str) -> dict | None:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                return json.loads(raw)
        except Exception:
            return None

    # 1. Try Wikipedia REST summary first for clean concept definitions
    topic = re.sub(r"^\s*(?:what\s+is|define|explain|meaning\s+of|state)\s+", "", q, flags=re.I).strip(" ?.")
    if topic:
        wiki_url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(topic.replace(" ", "_"))
        wdata = _fetch_json(wiki_url)
        if isinstance(wdata, dict):
            extract = re.sub(r"\s+", " ", str(wdata.get("extract") or "")).strip()
            if len(extract) >= 40 and "may refer to:" not in extract.lower():
                sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", extract) if len(s.strip()) >= 25]
                if sents:
                    return "\n  ".join(sents[:2])[:420], []

    # 2. Fallback to DuckDuckGo Instant Answer API
    ddg_url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode({
        "q": query_str,
        "format": "json",
        "no_html": "1",
        "skip_disambig": "1",
    })
    ddata = _fetch_json(ddg_url)
    if isinstance(ddata, dict):
        abs_txt = re.sub(r"\s+", " ", str(ddata.get("AbstractText") or "")).strip()
        if len(abs_txt) >= 35:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", abs_txt) if len(s.strip()) >= 25]
            if sents:
                return "\n  ".join(sents[:2])[:420], []

    return None, []


# --- PRESENTATION_SAFEGUARD_PATCH ---
def _ps_clean_formulas(formulas: list[str]) -> list[str]:
    out: list[str] = []
    for f in (formulas or []):
        s = re.sub(r"\s+", " ", str(f or "")).strip(" .;,:")
        if len(s) < 6 or len(s) > 65:
            continue
        if s.endswith("?") or re.search(r"(?:=|\+|-|\*|/|⇌|→)\s*$", s):
            continue
        if re.search(r"=\s*=|\+\s*\+|-\s*-", s):
            continue
        if s.count("(") != s.count(")") or s.count("[") != s.count("]"):
            continue
        if re.fullmatch(r"[A-Za-z0-9_]+\s*=\s*-?\d+", s):
            continue
        if s not in out:
            out.append(s)
    return out[:3]


_orig_ps_extract = _u_extract_formulas
def _u_extract_formulas(question: str, refs: list[dict], db_path: str, old_formulas: list[str]) -> list[str]:
    return _ps_clean_formulas(_orig_ps_extract(question, refs, db_path, old_formulas))


# --- THREE_TIER_GOLD_KB ---
def _gold_norm(text: str) -> str:
    s = (text or "").lower().strip()
    s = re.sub(r"^\s*(?:what\s+is|what\s+are|define|explain|state|describe|meaning\s+of|formula\s+for|derive)\s+", "", s)
    s = re.sub(r"\b(?:a|an|the)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _gold_lookup(question: str, subject: str | None = None) -> tuple[str | None, list[str]]:
    import json
    base_dir = Path(__file__).resolve().parent
    q_norm = _gold_norm(question)
    if not q_norm:
        return None, []
    q_words = {w for w in q_norm.split() if len(w) >= 3}

    # Tier 1: Gold NCERT KB
    gold_path = base_dir / "ncert_gold_kb.json"
    if gold_path.exists():
        try:
            gdata = json.loads(gold_path.read_text(encoding="utf-8"))
            subjs = [subject.strip()] if subject and subject.strip() in gdata else list(gdata.keys())
            best_score = 0
            best_entry = None
            for sk in subjs:
                for k, entry in (gdata.get(sk) or {}).items():
                    kn = _gold_norm(k)
                    if not kn:
                        continue
                    if kn == q_norm:
                        return str(entry.get("summary") or ""), list(entry.get("formulas") or [])
                    k_words = {w for w in kn.split() if len(w) >= 3}
                    overlap = len(q_words & k_words)
                    if overlap > 0 and (kn in q_norm or q_norm in kn or overlap == len(k_words)):
                        sc = overlap * 10 + (5 if kn in q_norm else 0)
                        if sc > best_score:
                            best_score = sc
                            best_entry = entry
            if best_entry:
                return str(best_entry.get("summary") or ""), list(best_entry.get("formulas") or [])
        except Exception:
            pass

    # Tier 2: Expanded PCMB Wiki Cache (best token-overlap match, not first-hit)
    cache_path = base_dir / "pcm_wiki_cache.json"
    if cache_path.exists():
        try:
            cdata = json.loads(cache_path.read_text(encoding="utf-8"))
            subjs = [subject.strip()] if subject and subject.strip() in cdata else list(cdata.keys())
            best_sc = 0
            best_val = None
            for sk in subjs:
                for k, val in (cdata.get(sk) or {}).items():
                    kn = _gold_norm(k)
                    if not kn or not val:
                        continue
                    if kn == q_norm:
                        return str(val), []
                    k_words = {w for w in kn.split() if len(w) >= 3}
                    overlap = len(q_words & k_words)
                    if overlap > 0 and (kn in q_norm or overlap >= max(1, len(k_words))):
                        sc = overlap * 10 + (6 if kn in q_norm else 0) - abs(len(k_words) - len(q_words))
                        if sc > best_sc:
                            best_sc = sc
                            best_val = str(val)
            if best_val and best_sc >= 10:
                return best_val, []
        except Exception:
            pass

    return None, []


# --- HEADER_AND_CLIP_CLEANUP ---
def _hc_clean_text(txt: str) -> str:
    s = re.sub(r"\s+", " ", str(txt or "")).strip()
    if not s:
        return ""
    # Strip leading page number glued to an ALL-CAPS running header, e.g. "235REDOX REACTIONS Chemistry..."
    s = re.sub(r"^\d{1,4}(?=[A-Z]{2,})[A-Z0-9\s\-]{4,45}?(?=\b[A-Z][a-z]{2,}\b)\s*", "", s)
    # Strip standalone leading page number + all-caps title prefix if followed by sentence case
    s = re.sub(r"^\d{1,4}\s+(?:[A-Z]{2,}\s+){1,5}(?=[A-Z][a-z]{2,})", "", s)
    return s.strip()


def _hc_clean_snippet(txt: str, limit: int = 210) -> str:
    s = _hc_clean_text(txt)
    if len(s) <= limit:
        return s
    cut = s[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return re.sub(r"\b[A-Za-z]{1,10}$", "", cut).rstrip(" ,;:-") + "..."


_orig_hc_solve = solve_doubt


def solve_doubt(question: str, subject: str | None = None, **kwargs):
    res = _orig_hc_solve(question, subject=subject, **kwargs)
    if isinstance(res, dict):
        if isinstance(res.get("summary"), str):
            res["summary"] = _hc_clean_text(res["summary"])
        refs = res.get("references")
        if isinstance(refs, list):
            for item in refs:
                if isinstance(item, dict):
                    for field in ("snippet", "text", "excerpt"):
                        if isinstance(item.get(field), str):
                            item[field] = _hc_clean_snippet(item[field], limit=215)
    return res
