import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE_FILE = Path("pcm_wiki_cache.json")

PCM_TOPICS = {
    "Physics": [
        "Units and measurements", "Dimensional analysis", "Kinematics", "Velocity",
        "Acceleration", "Projectile motion", "Circular motion", "Newton's laws of motion",
        "Inertia", "Momentum", "Impulse", "Friction", "Work", "Kinetic energy",
        "Potential energy", "Conservation of energy", "Power", "Center of mass",
        "Torque", "Angular momentum", "Moment of inertia", "Gravitation",
        "Escape velocity", "Orbital speed", "Stress", "Strain", "Hooke's law",
        "Young's modulus", "Viscosity", "Surface tension", "Bernoulli's principle",
        "Thermal expansion", "Heat capacity", "First law of thermodynamics",
        "Second law of thermodynamics", "Entropy", "Kinetic theory of gases",
        "Simple harmonic motion", "Wave", "Doppler effect", "Electric charge",
        "Coulomb's law", "Electric field", "Gauss's law", "Electric potential",
        "Capacitance", "Electric current", "Ohm's law", "Kirchhoff's circuits laws",
        "Magnetic field", "Lorentz force", "Ampere's circuital law",
        "Electromagnetic induction", "Faraday's law of induction", "Lenz's law",
        "Inductance", "Alternating current", "Electromagnetic wave", "Reflection",
        "Refraction", "Snell's law", "Total internal reflection", "Lens",
        "Interference", "Diffraction", "Polarization", "Photoelectric effect",
        "Bohr model", "Radioactive decay", "Semiconductor", "p-n junction",
    ],
    "Chemistry": [
        "Mole (unit)", "Stoichiometry", "Limiting reagent", "Molarity", "Molality",
        "Atomic orbital", "Quantum number", "Aufbau principle", "Pauli exclusion principle",
        "Hund's rule", "Periodic table", "Ionization energy", "Electronegativity",
        "Ionic bond", "Covalent bond", "VSEPR theory", "Hybridization",
        "Molecular orbital theory", "Hydrogen bond", "Intermolecular force",
        "Chemical thermodynamics", "Enthalpy", "Hess's law", "Gibbs free energy",
        "Chemical equilibrium", "Le Chatelier's principle", "Equilibrium constant",
        "Acid", "Base", "Buffer solution", "Solubility product", "Redox",
        "Oxidation state", "Electrochemistry", "Galvanic cell", "Nernst equation",
        "Electrolysis", "Chemical kinetics", "Activation energy", "Catalysis",
        "Isomer", "Functional group", "Nucleophile", "Electrophile",
        "SN1 reaction", "SN2 reaction", "Aldehyde", "Ketone", "Carboxylic acid",
        "Amine", "Polymer", "Biomolecule",
    ],
    "Maths": [
        "Set (mathematics)", "Subset", "Venn diagram", "Relation (mathematics)",
        "Function (mathematics)", "Domain of a function", "Range of a function",
        "Trigonometric functions", "Complex number", "Quadratic equation",
        "Arithmetic progression", "Geometric progression", "Permutation",
        "Combination", "Binomial theorem", "Sequence", "Series (mathematics)",
        "Straight line", "Conic section", "Circle", "Parabola", "Ellipse",
        "Hyperbola", "Three-dimensional space", "Limit (mathematics)",
        "Continuous function", "Derivative", "Chain rule", "Integral",
        "Definite integral", "Differential equation", "Vector space", "Dot product",
        "Cross product", "Matrix (mathematics)", "Determinant", "Probability",
        "Bayes' theorem",
    ],
}


def to_ncert_style(extract: str) -> str | None:
    txt = re.sub(r"\s+", " ", str(extract or "")).strip()
    if len(txt) < 35 or "may refer to:" in txt.lower():
        return None
    # Strip IPA/pronunciation/literal notes in parentheses
    txt = re.sub(r"\s*\([^)]*(?:/|IPA|pronunciation|lit\.)[^)]*\)", "", txt)
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", txt) if len(s.strip()) >= 22]
    kept: list[str] = []
    for s in sents:
        if len(s) <= 220:
            kept.append(s)
        if len(kept) == 2:
            break
    if not kept and sents:
        trimmed = sents[0][:220].rsplit(" ", 1)[0].rstrip(".,;:")
        kept = [trimmed + "."] if trimmed else []
    return "\n  ".join(kept)[:420] if kept else None


def fetch_wiki_summary(title: str) -> str | None:
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
    req = urllib.request.Request(url, headers={"User-Agent": "GyanYantra-NCERT-Cache/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        return to_ncert_style(data.get("extract") or "")
    except Exception:
        return None


def save_cache(cache: dict) -> None:
    tmp = CACHE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE_FILE)


def main() -> None:
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    total = sum(len(v) for v in PCM_TOPICS.values())
    done = 0
    since_save = 0

    for subj, topics in PCM_TOPICS.items():
        subj_map = cache.setdefault(subj, {})
        for topic in topics:
            done += 1
            key = topic.lower()
            if key in subj_map and subj_map[key]:
                continue
            summary = fetch_wiki_summary(topic)
            if summary:
                subj_map[key] = summary
                since_save += 1
                print(f"[{done}/{total}] Saved ({subj}): {topic}", flush=True)
            else:
                print(f"[{done}/{total}] Skipped ({subj}): {topic}", flush=True)
            if since_save >= 5:
                save_cache(cache)
                since_save = 0
            time.sleep(0.15)

    save_cache(cache)
    saved = sum(len(v) for v in cache.values() if isinstance(v, dict))
    print(f"Done. Total cached PCM concept entries: {saved} in {CACHE_FILE}", flush=True)


if __name__ == "__main__":
    main()

