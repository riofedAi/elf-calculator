"""
Simulateur officiel de l'Elf Calculator (Kaggle Santa 2026).

Reproduit fidelement les regles du juge Kaggle (cf. notebook officiel,
fonction `replay`) :

  - 48 registres, numerotes 0..47 ; les valeurs de depart occupent les
    registres 0..n-1, les autres sont vides (None) ;
  - une instruction [op, i, j, d] calcule R[i] op R[j] et ecrit le resultat
    dans R[d] (l'ancienne valeur de R[d] est remplacee) ;
  - op est l'un de "+", "-", "*", "/" ; la division doit etre exacte ;
  - toute valeur PRODUITE par une instruction doit etre un entier dans
    [1, value_limit] (pas de zero, pas de negatif) ;
  - chaque instruction coute exactement 1, meme si elle est inutile ;
  - chaque cible doit apparaitre comme resultat d'au moins une instruction
    (les cibles egales a une valeur de depart sont gratuites) ;
  - un programme compte au plus 4096 instructions.

Ce module est la reference de verite du projet : tout programme genere par
le solveur doit etre accepte par `replay` sans exception.
"""
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass

csv.field_size_limit(10 ** 9)

NREG = 48                 # nombre de registres du calculateur
MAX_INSTRUCTIONS = 4096   # taille maximale d'un programme (regle officielle)
OPS = ("+", "-", "*", "/")
PROGRAM_CELL_BYTES = 131072  # taille maximale de la cellule "program" du CSV


class RuleViolation(ValueError):
    """Instruction ou programme illegal (equivalent du ValueError du juge)."""

    def __init__(self, step, message):
        self.step = step  # numero de l'instruction fautive (None si global)
        super().__init__(f"step {step}: {message}" if step is not None else message)


@dataclass
class Puzzle:
    """Un puzzle : valeurs de depart, cibles, limite de valeur, registres."""

    id: str
    starts: list                 # valeurs initiales (registres 0..n-1)
    targets: list                # cibles a produire
    limit: int                   # value_limit
    registers: int = NREG
    family: str = ""             # metadonnees practice (facultatives)
    design_tier: str = ""
    lower_bound: int | None = None

    @property
    def new_targets(self) -> list:
        """Cibles absentes des valeurs de depart, triees (la borne triviale)."""
        return sorted(set(self.targets) - set(self.starts))


def load_puzzles(path) -> dict:
    """Charge practice_puzzles.csv ou puzzles.csv -> {id: Puzzle}.

    Les colonnes family / design_tier / lower_bound sont facultatives : elles
    n'existent que dans le fichier d'entrainement.
    """
    out = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            lb = r.get("lower_bound")
            out[r["id"]] = Puzzle(
                r["id"],
                json.loads(r["starting_values"]),
                json.loads(r["targets"]),
                int(r["value_limit"]),
                int(r["registers"]),
                r.get("family") or "",
                r.get("design_tier") or "",
                int(lb) if lb else None,
            )
    return out


def replay(p: Puzzle, program, trace: bool = False):
    """Rejoue un programme selon les regles officielles.

    Retourne le nombre d'instructions (le score du puzzle), ou leve
    RuleViolation des la premiere regle enfreinte.

    trace=True retourne en plus (steps, final_regs) :
      steps = [(i, j, d, a, b, v), ...] une entree par instruction
      (a = R[i], b = R[j], v = valeur produite), final_regs = etat final
      des registres. Sert au validateur et aux futurs optimiseurs.
    """
    if len(program) > MAX_INSTRUCTIONS:
        raise RuleViolation(None, f"more than {MAX_INSTRUCTIONS} instructions")
    regs = list(p.starts) + [None] * (p.registers - len(p.starts))
    need = set(p.targets) - set(p.starts)
    L = p.limit
    steps = []
    for step, ins in enumerate(program):
        if not (isinstance(ins, (list, tuple)) and len(ins) == 4):
            raise RuleViolation(step, "malformed instruction")
        op, i, j, d = ins
        for r in (i, j, d):
            if type(r) is not int or not 0 <= r < p.registers:
                raise RuleViolation(step, f"bad register {r!r}")
        a, b = regs[i], regs[j]
        if a is None or b is None:
            raise RuleViolation(step, "reads an empty register")
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        elif op == "/":
            if b == 0:
                raise RuleViolation(step, "division by zero")
            if a % b:
                raise RuleViolation(step, f"inexact division {a}/{b}")
            v = a // b
        else:
            raise RuleViolation(step, f"unknown operator {op!r}")
        if not 1 <= v <= L:
            raise RuleViolation(step, f"value {v} outside [1, {L}]")
        steps.append((i, j, d, a, b, v))
        regs[d] = v
        need.discard(v)
    if need:
        raise RuleViolation(None, f"{len(need)} targets never produced")
    if trace:
        return len(program), steps, regs
    return len(program)


def describe(p: Puzzle) -> dict:
    """Statistiques rapides d'un puzzle (pour l'inspection des donnees)."""
    new = p.new_targets
    return {
        "id": p.id,
        "n_starts": len(p.starts),
        "n_targets": len(new),
        "min_target": new[0] if new else None,
        "max_target": new[-1] if new else None,
        "max_bits": max((t.bit_length() for t in new), default=0),
        "limit_bits": p.limit.bit_length(),
        "lower_bound": p.lower_bound,
        "family": p.family,
        "design_tier": p.design_tier,
    }


def main():
    ap = argparse.ArgumentParser(description="Statistiques sur un fichier de puzzles.")
    ap.add_argument("--puzzles", default="data/practice_puzzles.csv")
    args = ap.parse_args()
    puzzles = load_puzzles(args.puzzles)
    rows = [describe(p) for p in puzzles.values()]
    n_new = sum(r["n_targets"] for r in rows)
    lb = sum(r["lower_bound"] for r in rows if r["lower_bound"])
    print(f"{len(rows)} puzzles | {n_new:,} nouvelles cibles "
          f"(borne triviale du score) | somme lower_bound = {lb:,}")
    fams = {}
    for r in rows:
        fams.setdefault(r["family"], []).append(r)
    for fam, rs in sorted(fams.items()):
        print(f"  {fam:>14}: {len(rs):>3} puzzles | cibles moy. "
              f"{sum(r['n_targets'] for r in rs) / len(rs):.1f} | LB moy. "
              f"{sum(r['lower_bound'] or 0 for r in rs) / len(rs):.1f}")


if __name__ == "__main__":
    main()
