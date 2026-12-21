"""
Moteur principal (phase 3) : orchestre la resolution, la validation et le
cache des solutions.

Le contrat de correction est un INVARIANT : chaque programme produit par une
strategie est rejoue par le simulateur officiel avant d'etre retenu. Aucune
solution illegale ne quitte jamais ce module.

Fonctions :
  solve_puzzle(p, name)        -> programme pour un puzzle, strategie name
  solve_all(puzzles, names)    -> {name: {pid: programme}} + timings
                                  (les echecs eventuels d'une strategie sont
                                  enregistres, jamais masques)
  merge_best(puzzles, *srcs)   -> programme valide le plus court par puzzle
  load_solutions / save_solutions -> cache JSON pour ne rien perdre entre
                                  deux experimentations

Usage :
  python solver.py --puzzles data/practice_puzzles.csv --strategies binary,window
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from calculator import RuleViolation, load_puzzles, replay
from search import forward  # noqa: F401  (enregistre les strategies dans SOLVERS)

ROOT = Path(__file__).resolve().parent


def solve_puzzle(p, name: str) -> list:
    """Resout un puzzle avec la strategie name (doit exister)."""
    try:
        fn = forward.SOLVERS[name]
    except KeyError:
        raise KeyError(f"strategie inconnue {name!r}; "
                       f"disponibles: {sorted(forward.SOLVERS)}") from None
    return fn(p)


def solve_all(puzzles, names, validate: bool = True):
    """Resout tous les puzzles avec chaque strategie.

    Retourne (solved, times, failures) :
      solved   = {name: {pid: programme}}
      times    = {name: {pid: secondes}}
      failures = [(name, pid, message), ...]  (une strategie peut echouer sur
                 un puzzle sans casser le run global)
    Si validate=True (defaut), chaque programme est rejoue avec le simulateur
    officiel : le programme n'est retenu QUE si replay() l'accepte.
    """
    solved, times, failures = {}, {}, []
    for name in names:
        fn = forward.SOLVERS[name]
        by_pid, by_time = {}, {}
        for pid, p in puzzles.items():
            t0 = time.perf_counter()
            try:
                prog = fn(p)
                if validate:
                    replay(p, prog)            # invariant de correction
            except (RuleViolation, ValueError, AssertionError, RuntimeError,
                    RecursionError) as e:
                failures.append((name, pid, f"{type(e).__name__}: {e}"))
                continue
            by_time[pid] = time.perf_counter() - t0
            by_pid[pid] = prog
        solved[name], times[name] = by_pid, by_time
    return solved, times, failures


def merge_best(puzzles, *sources) -> dict:
    """Garde le programme VALIDE le plus court par puzzle, toutes sources.

    Un programme illégal est ignore (jamais retenu), une source partielle
    n'est pas un probleme. Fusionner ne peut jamais degrader le score.
    """
    best = {}
    for src in sources:
        for pid, prog in src.items():
            p = puzzles.get(pid)
            if p is None:
                continue
            try:
                n = replay(p, prog)
            except RuleViolation:
                continue
            if pid not in best or n < len(best[pid]):
                best[pid] = prog
    return best


def load_solutions(path) -> dict:
    """Charge un cache {pid: programme} (JSON). Fichier absent = vide."""
    path = Path(path)
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_solutions(path, programs) -> None:
    """Sauvegarde atomique d'un cache de solutions (JSON compact)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(programs, f, separators=(",", ":"))
    os.replace(tmp, path)


def total_len(programs) -> int:
    return sum(len(prog) for prog in programs.values())


def main():
    ap = argparse.ArgumentParser(description="Solveur Elf Calculator (phase 3).")
    ap.add_argument("--puzzles", default=str(ROOT / "data" / "practice_puzzles.csv"))
    ap.add_argument("--strategies", default="binary,window",
                    help="noms separes par des virgules (defaut: binary,window)")
    ap.add_argument("--solutions-dir", default=str(ROOT / "solutions"))
    args = ap.parse_args()

    puzzles = load_puzzles(args.puzzles)
    names = [s.strip() for s in args.strategies.split(",") if s.strip()]
    print(f"{len(puzzles)} puzzles | strategies: {names}")

    solved, times, failures = solve_all(puzzles, names)
    for name in names:
        save_solutions(Path(args.solutions_dir) / f"{name}.json", solved.get(name, {}))
        tot = total_len(solved.get(name, {}))
        n = len(solved.get(name, {}))
        sec = sum(times.get(name, {}).values())
        print(f"  {name:>10}: {tot:>9,} instructions sur {n}/{len(puzzles)} puzzles "
              f"({tot / max(n, 1):.1f} / puzzle, {sec:.1f}s)")
    for name, pid, msg in failures:
        print(f"  [!] echec {name} sur {pid}: {msg}")

    # fusion : cache existant + runs du jour -> le plus court par puzzle
    best_path = Path(args.solutions_dir) / "best.json"
    before = load_solutions(best_path)
    best = merge_best(puzzles, before, *solved.values())
    save_solutions(best_path, best)
    gained = total_len(before) - total_len(best)
    print(f"  {'BEST':>10}: {total_len(best):,} instructions "
          f"(cache: {total_len(before):,}, gain {gained:+,})")


if __name__ == "__main__":
    main()
