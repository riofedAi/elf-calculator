"""
Validateur de programmes et de soumissions (phase 1 + phase 10).

Rejoue chaque programme instruction par instruction avec le simulateur
officiel (calculator.replay) et verifie tout ce que le juge verifiera :

  - structure : liste d'instructions [op, i, j, d] bien formees ;
  - registres : indices entiers dans [0, 48) (True/False et flottants rejects),
    sources definies (pas de registre vide) ;
  - operations : uniquement + - * /, division exacte (pas de zero, pas de
    reste), valeur produite toujours dans [1, value_limit] ;
  - couverture : toutes les cibles produites au moins une fois ;
  - limites : <= 4096 instructions par puzzle, cellule "program" <= 131072
    octets ;
  - soumission : header "id,program", chaque id du fichier de puzzles
    present exactement une fois, aucun id inconnu, JSON parseable, UTF-8.

Usage :
  python validator.py --submission submission.csv --puzzles data/practice_puzzles.csv
  (exit code 0 si tout est valide, 1 sinon)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys

from calculator import (PROGRAM_CELL_BYTES, Puzzle, RuleViolation, load_puzzles,
                        replay)


def validate_program(p: Puzzle, program) -> dict:
    """Rejoue un programme ; retourne un rapport dict sans jamais lever."""
    rep = {
        "id": p.id, "ok": False, "n_instructions": None, "error": None,
        "step": None, "n_targets": len(set(p.targets)),
        "targets_free_from_starts": len(set(p.targets) & set(p.starts)),
        "targets_hit_by_instruction": 0,
    }
    try:
        n, steps, _ = replay(p, program, trace=True)
    except RuleViolation as e:
        rep["error"] = str(e)
        rep["step"] = e.step
        return rep
    except Exception as e:                      # toute autre erreur = programme illegal
        rep["error"] = f"{type(e).__name__}: {e}"
        return rep
    tset = set(p.targets)
    rep.update(
        ok=True,
        n_instructions=n,
        targets_hit_by_instruction=len(tset & {s[5] for s in steps}),
    )
    return rep


def read_submission(path):
    """Lit une soumission -> (programs, order, problems).

    problems = liste de chaines decrivant tout defaut structurel (header,
    doublons, JSON invalide, cellule trop grosse...).
    """
    problems, order, programs = [], [], {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.reader(f)
        try:
            header = next(rd)
        except StopIteration:
            return {}, [], ["fichier vide (pas de header)"]
        if header != ["id", "program"]:
            problems.append(f"header inattendu: {header} (attendu ['id', 'program'])")
        for k, row in enumerate(rd, start=2):
            if len(row) != 2:
                problems.append(f"ligne {k}: {len(row)} colonnes au lieu de 2")
                continue
            pid, cell = row
            if pid in programs:
                problems.append(f"ligne {k}: id {pid} en double")
                continue
            if len(cell.encode("utf-8")) > PROGRAM_CELL_BYTES:
                problems.append(f"ligne {k}: cellule 'program' > {PROGRAM_CELL_BYTES} octets")
            try:
                prog = json.loads(cell)
            except json.JSONDecodeError as e:
                problems.append(f"ligne {k}: JSON invalide ({e})")
                continue
            programs[pid] = prog
            order.append(pid)
    return programs, order, problems


def validate_submission(sub_path: str, puzzles_path: str, report_path: str | None = None) -> bool:
    """Validation complete d'un CSV de soumission contre un fichier de puzzles.

    Retourne True si la soumission est integralement valide, False sinon.
    Ecrit optionnellement un rapport par puzzle (CSV).
    """
    puzzles = load_puzzles(puzzles_path)
    programs, order, problems = read_submission(sub_path)

    # --- ids : presents exactement une fois, aucun inconnu, aucun manquant ----
    seen = set(order)
    dup = len(order) - len(seen)
    unknown = sorted(seen - set(puzzles))
    missing = sorted(set(puzzles) - seen)
    if dup:
        problems.append(f"{dup} id(s) en double")
    if unknown:
        problems.append(f"{len(unknown)} id(s) inconnus du fichier puzzles: {unknown[:5]}...")
    if missing:
        problems.append(f"{len(missing)} puzzle(s) absent(s) de la soumission, "
                        f"ex: {missing[:5]}")

    # --- replay de chaque programme ------------------------------------------
    rows, n_invalid, total = [], 0, 0
    for pid, p in puzzles.items():
        prog = programs.get(pid)
        if prog is None:
            rows.append({"id": pid, "ok": False, "n_instructions": None,
                         "error": "absent de la soumission", "step": None})
            n_invalid += 1
            continue
        rep = validate_program(p, prog)
        if not rep["ok"]:
            n_invalid += 1
        else:
            total += rep["n_instructions"]
        rows.append(rep)

    ok = not problems and n_invalid == 0 and len(programs) == len(puzzles)

    if report_path:
        import os
        parent = os.path.dirname(report_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(report_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    # --- rapport lisible ------------------------------------------------------
    print(f"Soumission  : {sub_path}")
    print(f"Puzzles     : {puzzles_path}  ({len(puzzles)} puzzles)")
    print(f"Programmes  : {len(programs)} | valides: {len(rows) - n_invalid} "
          f"| invalides: {n_invalid}")
    for msg in problems:
        print(f"  [!] {msg}")
    if n_invalid:
        bad = [r for r in rows if not r.get("ok")]
        for r in bad[:10]:
            print(f"  [!] {r['id']}: {r['error']}")
        if len(bad) > 10:
            print(f"  ... et {len(bad) - 10} autres")
    if ok:
        print(f"SCORE TOTAL : {total:,} instructions "
              f"({total / max(len(rows), 1):.1f} / puzzle en moyenne)")
        print("VALIDATION  : OK — aucune regle enfreinte.")
    else:
        print("VALIDATION  : ECHEC — soumission refusee.")
    if report_path:
        print(f"Rapport     : {report_path}")
    return ok


def main():
    ap = argparse.ArgumentParser(description="Validateur de soumission Elf Calculator.")
    ap.add_argument("--submission", required=True)
    ap.add_argument("--puzzles", required=True)
    ap.add_argument("--report", default=None, help="ecrire un rapport CSV par puzzle")
    args = ap.parse_args()
    ok = validate_submission(args.submission, args.puzzles, args.report)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
