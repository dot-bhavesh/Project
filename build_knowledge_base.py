import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

GOLD_FILE = Path("ncert_gold_kb.json")
CACHE_FILE = Path("pcm_wiki_cache.json")

# High-precision NCERT Class 11 & 12 definitions + canonical formulas
NCERT_GOLD = {
    "Physics": {
        "inertia": {
            "summary": "Inertia is the inherent property of a body by virtue of which it resists any change in its state of rest or uniform motion along a straight line unless acted upon by an external unbalanced force.",
            "formulas": ["F_net = 0 => a = 0 (Law of Inertia)", "p = m * v"],
        },
        "newtons laws of motion": {
            "summary": "First Law: A body remains at rest or in uniform motion unless acted upon by a net external force. Second Law: The rate of change of momentum is directly proportional to the applied force. Third Law: Every action has an equal and opposite reaction.",
            "formulas": ["F = dp/dt = m * a", "F_AB = -F_BA"],
        },
        "projectile motion": {
            "summary": "Projectile motion is the two-dimensional motion of an object thrown into the air with an initial velocity at an angle, moving solely under the constant downward acceleration due to gravity.",
            "formulas": ["T = (2 * v0 * sin θ) / g", "H = (v0^2 * sin^2 θ) / (2g)", "R = (v0^2 * sin 2θ) / g"],
        },
        "work energy theorem": {
            "summary": "The work-energy theorem states that the work done by the net force acting on a body is equal to the change in its kinetic energy.",
            "formulas": ["W_net = ΔK = (1/2)mv^2 - (1/2)mu^2"],
        },
        "gravitation": {
            "summary": "Newton's law of gravitation states that every particle in the universe attracts every other particle with a force directly proportional to the product of their masses and inversely proportional to the square of the distance between them.",
            "formulas": ["F = G * (m1 * m2) / r^2", "v_escape = √(2GM / R)"],
        },
        "simple harmonic motion": {
            "summary": "Simple harmonic motion (SHM) is a periodic oscillatory motion in which the restoring force is directly proportional to the displacement from the mean position and is always directed toward the mean position.",
            "formulas": ["F = -k * x", "a = -ω^2 * x", "T = 2π √(m / k)"],
        },
        "ohms law": {
            "summary": "Ohm's law states that the electric current flowing through a metallic conductor is directly proportional to the potential difference across its ends, provided temperature and physical conditions remain constant.",
            "formulas": ["V = I * R", "R = ρ * (L / A)"],
        },
        "photoelectric effect": {
            "summary": "The photoelectric effect is the phenomenon of emission of electrons from a metal surface when electromagnetic radiation of frequency greater than a threshold frequency falls on it.",
            "formulas": ["K_max = hν - φ0", "φ0 = hν0"],
        },
    },
    "Chemistry": {
        "equilibrium": {
            "summary": "Chemical or physical equilibrium is a dynamic state in a reversible process where the rate of the forward process equals the rate of the reverse process, resulting in no net change in macroscopic properties.",
            "formulas": ["Rate(forward) = Rate(reverse)", "Kc = [C]^c [D]^d / ([A]^a [B]^b)", "Kp = Kc (RT)^Δn"],
        },
        "le chateliers principle": {
            "summary": "Le Chatelier's principle states that if a system at equilibrium is subjected to a change in concentration, pressure, or temperature, the equilibrium shifts in the direction that tends to counteract or reduce the effect of that change.",
            "formulas": ["ΔG° = -RT ln K"],
        },
        "mole": {
            "summary": "One mole is the amount of a substance that contains as many elementary entities (atoms, molecules, or ions) as there are atoms in exactly 12 g of the carbon-12 isotope (6.022 × 10^23 entities).",
            "formulas": ["n = Given Mass / Molar Mass", "n = N / N_A  (N_A = 6.022 × 10^23 mol^-1)"],
        },
        "sn1 reaction": {
            "summary": "SN1 (Substitution Nucleophilic Unimolecular) is a two-step nucleophilic substitution reaction proceeding via a planar carbocation intermediate, where the rate depends only on the concentration of the substrate.",
            "formulas": ["Rate = k [R-X]", "Reactivity: 3° > 2° > 1° > CH3X"],
        },
        "sn2 reaction": {
            "summary": "SN2 (Substitution Nucleophilic Bimolecular) is a concerted one-step reaction in which the nucleophile attacks from the backside as the leaving group departs, causing complete inversion of configuration.",
            "formulas": ["Rate = k [R-X][Nu^-]", "Reactivity: CH3X > 1° > 2° > 3°"],
        },
        "hybridization": {
            "summary": "Hybridization is the intermixing of atomic orbitals of slightly different energies of the same atom to redistribute their energies and form an equal number of new equivalent hybrid orbitals.",
            "formulas": ["Steric Number = (1/2) [V + M - C + A]"],
        },
        "first law of thermodynamics": {
            "summary": "Energy can neither be created nor destroyed, although it may be transformed from one form to another; the change in internal energy equals heat supplied plus work done on the system.",
            "formulas": ["ΔU = q + w", "ΔH = ΔU + Δn_g RT"],
        },
        "nernst equation": {
            "summary": "The Nernst equation relates the reduction potential of an electrochemical cell or half-cell at non-standard conditions to its standard electrode potential, temperature, and reaction quotient.",
            "formulas": ["E_cell = E°_cell - (0.0591 / n) log Q  (at 298 K)"],
        },
    },
    "Maths": {
        "function": {
            "summary": "A relation f from a non-empty set A to a non-empty set B is called a function if every element of set A has one and only one unique image in set B.",
            "formulas": ["f: A -> B", "Range(f) ⊆ Codomain(B)"],
        },
        "derivative": {
            "summary": "The derivative of a function f(x) with respect to x measures the instantaneous rate of change of the function and geometrically represents the slope of the tangent to the curve at that point.",
            "formulas": ["f'(x) = lim(h->0) [f(x+h) - f(x)] / h", "d/dx (x^n) = n * x^(n-1)"],
        },
        "binomial theorem": {
            "summary": "The binomial theorem gives the algebraic expansion of positive integral powers of a binomial expression (a + b)^n as a sum of terms involving binomial coefficients.",
            "formulas": ["(a + b)^n = Σ [nCr * a^(n-r) * b^r]", "T_(r+1) = nCr * a^(n-r) * b^r"],
        },
        "quadratic equation": {
            "summary": "A quadratic equation is a second-degree polynomial equation of the form ax^2 + bx + c = 0 (where a ≠ 0), whose roots are determined by its discriminant D = b^2 - 4ac.",
            "formulas": ["x = (-b ± √(b^2 - 4ac)) / 2a", "α + β = -b/a,  αβ = c/a"],
        },
        "bayes theorem": {
            "summary": "Bayes' theorem describes the probability of an event based on prior knowledge of conditions related to the event, updating conditional probabilities when new evidence is known.",
            "formulas": ["P(E_i | A) = [P(E_i) P(A | E_i)] / Σ [P(E_j) P(A | E_j)]"],
        },
    },
        "photosynthesis": {
            "summary": "Photosynthesis is a physicochemical process by which green plants, algae, and certain bacteria use light energy to synthesize organic carbohydrates from carbon dioxide and water, releasing oxygen.",
            "formulas": ["6 CO2 + 12 H2O --(Light, Chlorophyll)--> C6H12O6 + 6 H2O + 6 O2"],
        },
        "mitosis": {
            "summary": "Mitosis is an equational cell division in which a parent cell divides to produce two genetically identical daughter cells with the same chromosome number as the parent.",
            "formulas": ["2n -> 2n + 2n (Prophase, Metaphase, Anaphase, Telophase)"],
        },
        "meiosis": {
            "summary": "Meiosis is a reductional cell division occurring in diploid germ cells that halves the chromosome number to produce four genetically diverse haploid gametes.",
            "formulas": ["2n -> n + n + n + n (Meiosis I & Meiosis II)"],
        },
        "dna replication": {
            "summary": "DNA replication is the semiconservative process by which a double-stranded DNA molecule produces two identical copies, each retaining one parental strand and one newly synthesized strand.",
            "formulas": ["5' -> 3' polymerization via DNA Polymerase"],
        },
    },
}

EXPANDED_TOPICS = {
    "Physics": [
        "Scalar (physics)", "Euclidean vector", "Uniform acceleration", "Relative velocity",
        "Centripetal force", "Banking of roads", "Coefficient of restitution", "Elastic collision",
        "Inelastic collision", "Rolling motion", "Parallel axis theorem", "Perpendicular axis theorem",
        "Kepler's laws of planetary motion", "Geostationary orbit", "Bulk modulus", "Shear modulus",
        "Pascal's law", "Archimedes' principle", "Stokes' law", "Reynolds number",
        "Capillary action", "Specific heat capacity", "Latent heat", "Conduction (heat)",
        "Convection", "Thermal radiation", "Stefan-Boltzmann law", "Wien's displacement law",
        "Isothermal process", "Adiabatic process", "Carnot cycle", "Degrees of freedom (physics and chemistry)",
        "Mean free path", "Resonance", "Standing wave", "Beats (acoustics)",
        "Electric dipole", "Electric flux", "Dielectric", "Drift velocity",
        "Resistivity", "Wheatstone bridge", "Potentiometer", "Biot-Savart law",
        "Solenoid", "Cyclotron", "Magnetic dipole", "Diamagnetism",
        "Paramagnetism", "Ferromagnetism", "Eddy current", "Transformer",
        "Power factor", "LC circuit", "Displacement current", "Refractive index",
        "Prism", "Compound microscope", "Telescope", "Huygens-Fresnel principle",
        "Double-slit experiment", "Brewster's angle", "de Broglie wavelength",
        "Heisenberg uncertainty principle", "Binding energy", "Nuclear fission",
        "Nuclear fusion", "Rectifier", "Zener diode", "Logic gate",
    ],
    "Chemistry": [
        "Empirical formula", "Avogadro constant", "Bohr model", "de Broglie wavelength",
        "Photoelectric effect", "Quantum mechanics", "Electron configuration",
        "Atomic radius", "Electron affinity", "Fajans' rules", "Dipole moment",
        "Resonance (chemistry)", "Sigma bond", "Pi bond", "Ideal gas law",
        "Van der Waals equation", "Internal energy", "Spontaneous process",
        "Entropy", "Law of mass action", "Ionic product of water", "pH",
        "Common-ion effect", "Salt hydrolysis", "Disproportionation",
        "Standard electrode potential", "Kohlrausch's law", "Fuel cell",
        "Corrosion", "Rate equation", "Order of reaction", "Molecularity",
        "Half-life", "Arrhenius equation", "Adsorption", "Colloid",
        "Tyndall effect", "Coordination complex", "Ligand", "Crystal field theory",
        "Inductive effect", "Electromeric effect", "Hyperconjugation",
        "Carbocation", "Carbanion", "Free radical", "Alkane", "Alkene", "Alkyne",
        "Benzene", "Aromaticity", "Haloalkane", "Alcohol", "Phenol", "Ether",
        "Aldol condensation", "Cannizzaro reaction", "Carbohydrate", "Amino acid", "Protein", "Nucleic acid",
    ],
    "Maths": [
        "Union (set theory)", "Intersection (set theory)", "Complement (set theory)",
        "Cartesian product", "Equivalence relation", "Injective function", "Surjective function",
        "Bijection", "Inverse function", "Radian", "Trigonometric identities",
        "Argand diagram", "Modulus of a complex number", "Linear inequality",
        "Factorial", "Pascal's triangle", "Arithmetic mean", "Geometric mean",
        "Slope", "Eccentricity (mathematics)", "Focus (geometry)", "Directrix",
        "Direction cosines", "L'Hopital's rule", "Differentiability",
        "Rolle's theorem", "Mean value theorem", "Maxima and minima",
        "Integration by parts", "Integration by substitution", "Area under the curve",
        "Order and degree of differential equation", "Scalar projection",
        "Transpose", "Symmetric matrix", "Skew-symmetric matrix", "Inverse of a matrix",
        "Cramer's rule", "Conditional probability", "Random variable", "Binomial distribution",
    ],
}


def to_ncert_style(extract: str) -> str | None:
    txt = re.sub(r"\s+", " ", str(extract or "")).strip()
    if len(txt) < 35 or "may refer to:" in txt.lower():
        return None
    txt = re.sub(r"\s*\([^)]*(?:/|IPA|pronunciation|lit\.)[^)]*\)", "", txt)
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", txt) if len(s.strip()) >= 22]
    kept: list[str] = []
    for s in sents:
        if len(s) <= 225:
            kept.append(s)
        if len(kept) == 2:
            break
    if not kept and sents:
        trimmed = sents[0][:225].rsplit(" ", 1)[0].rstrip(".,;:")
        kept = [trimmed + "."] if trimmed else []
    return "\n  ".join(kept)[:440] if kept else None


def fetch_wiki(title: str) -> str | None:
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
    req = urllib.request.Request(url, headers={"User-Agent": "GyanYantra-NCERT-KB/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        return to_ncert_style(data.get("extract") or "")
    except Exception:
        return None


def save_json(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    save_json(GOLD_FILE, NCERT_GOLD)
    print(f"Saved {sum(len(v) for v in NCERT_GOLD.values())} Gold NCERT entries to {GOLD_FILE}", flush=True)

    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    total = sum(len(v) for v in EXPANDED_TOPICS.values())
    done = 0
    since_save = 0

    for subj, topics in EXPANDED_TOPICS.items():
        subj_map = cache.setdefault(subj, {})
        for topic in topics:
            done += 1
            key = re.sub(r"\s*\([^)]*\)$", "", topic).strip().lower()
            if key in subj_map and subj_map[key]:
                continue
            summary = fetch_wiki(topic)
            if summary:
                subj_map[key] = summary
                since_save += 1
                print(f"[{done}/{total}] Cached ({subj}): {key}", flush=True)
            else:
                print(f"[{done}/{total}] Skipped ({subj}): {key}", flush=True)
            if since_save >= 5:
                save_json(CACHE_FILE, cache)
                since_save = 0
            time.sleep(0.12)

    save_json(CACHE_FILE, cache)
    total_cached = sum(len(v) for v in cache.values() if isinstance(v, dict))
    print(f"All done! Total cached PCMB entries in {CACHE_FILE}: {total_cached}", flush=True)


if __name__ == "__main__":
    main()

