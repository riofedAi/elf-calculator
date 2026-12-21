#!/usr/bin/env python3
"""
Point d'entree unique : python solve.py

Pipeline complet :
  1. charge les puzzles ;
  2. resout avec les strategies demandees (defaut : baseline phase 3) ;
  3. valide chaque programme avec le simulateur officiel (invariant) ;
  4. fusionne (programme le plus court par puzzle) et met a jour le cache ;
  5. ecrit le benchmark (benchmark.csv + summary.json) ;
  6. genere submission.csv ;
  7. relit et valide integralement le CSV (exit 1 si le moindre defaut).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from benchmark import run
from solver import ROOT, save_solutions
from submission import write_submission
from validator import validate_submission


def main():
    ap = argparse.ArgumentParser(description="solve.py -> submission.csv valide")
    ap.add_argument("--puzzles", default=str(ROOT / "data" / "practice_puzzles.csv"))
    ap.add_argument("--strategies", default="binary,window")
    ap.add_argument("--out", default=str(ROOT / "submission.csv"))
    ap.add_argument("--solutions-dir", default=str(ROOT / "solutions"))
    ap.add_argument("--results-dir", default=str(ROOT / "results"))
    args = ap.parse_args()
    names = [s.strip() for s in args.strategies.split(",") if s.strip()]

    puzzles, best, rows, summary = run(
        args.puzzles, names, solutions_dir=args.solutions_dir,
        results_dir=args.results_dir, quiet=True,
    )
    for n in names:
        b = summary["strategies"][n]
        print(f"  {n:>8}: {b['total']:>9,} instructions ({b['seconds']:.1f}s, "
              f"echecs {b['failures']})")
    b = summary["best"]
    print(f"  {'BEST':>8}: {b['total']:>9,} | lower_bound {b['sum_lower_bound']:,} "
          f"| gap {b['total_gap']:,} | ratio x{b['global_ratio']}")
    save_solutions(Path(args.solutions_dir) / "best.json", best)  # cache fusionne

    write_submission(args.out, puzzles, best)
    print(f"Soumission : {args.out}")
    ok = validate_submission(args.out, args.puzzles,
                             report_path=str(Path(args.results_dir) / "validation.csv"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
