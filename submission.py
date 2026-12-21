"""
Generation de la soumission Kaggle (phase 9).

Format officiel :
  id,program
  practice_0001,"[[\"+\",0,0,1],...]"
  ...

  - header exactement "id,program" ;
  - une ligne par puzzle du fichier, dans l'ordre du fichier, chaque id une
    seule fois ;
  - la cellule "program" est le JSON compact du programme (separateurs sans
    espaces), echappe par le module csv standard (guillemets doubles) ;
  - cellule <= 131072 octets, encodage UTF-8.

La soumission generee est relue puis validee integralement avant d'etre
declaree bonne (aucune solution invalide ne doit etre envoyee).

Usage :
  python submission.py --solutions solutions/best.json --out submission.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import csv

from calculator import PROGRAM_CELL_BYTES, load_puzzles
from solver import ROOT
from validator import validate_submission


def write_submission(path, puzzles, programs) -> None:
    """Ecrit le CSV de soumission pour tous les puzzles, dans leur ordre.

    programs doit contenir une entree (programme valide) pour chaque puzzle ;
    une entree manquante leve une erreur plutot que d'ecrire une ligne vide.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid, p in puzzles.items():
            if pid not in programs:
                raise ValueError(f"pas de programme pour {pid} : soumission incomplete")
            cell = json.dumps(programs[pid], separators=(",", ":"))
            if len(cell.encode("utf-8")) > PROGRAM_CELL_BYTES:
                raise ValueError(f"{pid}: cellule 'program' > {PROGRAM_CELL_BYTES} octets")
            w.writerow([pid, cell])


def main():
    ap = argparse.ArgumentParser(description="Genere et valide submission.csv.")
    ap.add_argument("--solutions", default=str(ROOT / "solutions" / "best.json"))
    ap.add_argument("--puzzles", default=str(ROOT / "data" / "practice_puzzles.csv"))
    ap.add_argument("--out", default=str(ROOT / "submission.csv"))
    ap.add_argument("--report", default=str(ROOT / "results" / "validation.csv"))
    args = ap.parse_args()

    with open(args.solutions, encoding="utf-8") as f:
        programs = json.load(f)
    puzzles = load_puzzles(args.puzzles)
    write_submission(args.out, puzzles, programs)
    print(f"Soumission ecrite : {args.out} "
          f"({sum(len(p) for p in programs.values()):,} instructions au total)")
    ok = validate_submission(args.out, args.puzzles, report_path=args.report)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
