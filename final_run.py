#!/usr/bin/env python3
"""
Orchestrateur final : produit submission.csv pour les 1000 puzzles reels.

Pipeline par etapes (chaque etape est reprise sans refaire le travail deja
cache — les solutions sont stockees par strategie dans solutions/) :

  solve   : strategies Python en parallele (2 coeurs)
            binary, window w=4..7, neighbour k_near=6 et 12
            — chaque programme valide par replay avant d'etre retenu
  merge   : portfolio = cache Python + JSONL beam + sample_submission
            -> le programme VALIDE le plus court par puzzle (best.json)
  shrink  : passe de reecriture exacte + dce sur le best (best_shrunk.json)
  submit  : ecrit submission.csv puis le relit et le valide integralement

Usage :
  python final_run.py solve
  python final_run.py merge [--beams results/beam_w3.jsonl results/beam_w10.jsonl]
  python final_run.py shrink
  python final_run.py submit
  python final_run.py all     # solve -> merge -> shrink -> submit (sans beam)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from calculator import RuleViolation, load_puzzles, replay
from search.forward import SOLVERS
from search.neighbor import solve_neighbour
from optimizer import shrink_all
from solver import merge_best, save_solutions, load_solutions
from submission import write_submission
from validator import read_submission, validate_submission

PUZZLES = ROOT / "data" / "puzzles.csv"
SAMPLE = ROOT / "data" / "sample_submission.csv"
SOL_DIR = ROOT / "solutions"
RES_DIR = ROOT / "results"

# strategies Python du portfolio : (nom de cache, callable, params)
STRATS = [
    ("binary", lambda p: SOLVERS["binary"](p), {}),
    ("window4", lambda p: SOLVERS["window"](p, 4), {}),
    ("window5", lambda p: SOLVERS["window"](p, 5), {}),
    ("window6", lambda p: SOLVERS["window"](p, 6), {}),
    ("window7", lambda p: SOLVERS["window"](p, 7), {}),
    ("neigh6", lambda p: solve_neighbour(p, 6, 6), {}),
    ("neigh12", lambda p: solve_neighbour(p, 6, 12), {}),
]


def _worker(job):
    """Resout un puzzle pour une strategie (au niveau module pour Pool)."""
    pid, name, fn_key, params = job
    p = PUZZLES_CACHE[pid]
    t0 = time.perf_counter()
    try:
        if fn_key == "neighbour":
            prog = solve_neighbour(p, params.get("w", 6), params.get("k_near", 6))
        else:
            prog = SOLVERS[fn_key](p, params["w"]) if "w" in params else SOLVERS[fn_key](p)
        replay(p, prog)                     # invariant de correction
        return pid, name, prog, None, time.perf_counter() - t0
    except (RuleViolation, ValueError, AssertionError, RuntimeError,
            RecursionError, MemoryError) as e:
        return pid, name, None, f"{type(e).__name__}: {e}", time.perf_counter() - t0


PUZZLES_CACHE = {}


def _init(puzzles):
    global PUZZLES_CACHE
    PUZZLES_CACHE = puzzles


def stage_solve(puzzles, workers: int = 2):
    """Resout toutes les strategies manquantes (cache par strategie complete)."""
    jobs = []
    for name, _fn, params in STRATS:
        path = SOL_DIR / f"{name}.json"
        if path.exists() and len(load_solutions(path)) == len(puzzles):
            print(f"  {name}: cache complet, saute")
            continue
        fn_key = "neighbour" if name.startswith("neigh") else name.rstrip("4567")
        if name.startswith("window"):
            fn_key, params = "window", {"w": int(name[-1])}
        elif name.startswith("neigh"):
            fn_key, params = "neighbour", {"w": 6, "k_near": int(name[5:])}
        jobs.extend((pid, name, fn_key, params) for pid in puzzles)
    if not jobs:
        return
    print(f"  {len(jobs)} resolutions en queue ({len(jobs) // len(STRATS)} par strategie)")
    results = {}
    t0 = time.perf_counter()
    with Pool(workers, initializer=_init, initargs=(puzzles,)) as pool:
        for k, (pid, name, prog, err, dt) in enumerate(
                pool.imap_unordered(_worker, jobs, chunksize=8), start=1):
            if err:
                print(f"  [!] {name}/{pid}: {err}")
                continue
            results.setdefault(name, {})[pid] = prog
            if k % 500 == 0:
                print(f"  {k}/{len(jobs)} ({time.perf_counter() - t0:.0f}s)", flush=True)
    for name, progs in results.items():
        save_solutions(SOL_DIR / f"{name}.json", progs)
        tot = sum(len(x) for x in progs.values())
        print(f"  {name}: {tot:,} instructions ({tot / max(len(progs), 1):.1f}/puzzle)")
    print(f"  solve termine en {time.perf_counter() - t0:.0f}s")


def stage_merge(puzzles, beams: list[Path], out_name="best.json"):
    """Portfolio : tous les caches + beam JSONL + sample -> le plus court valide."""
    sources = []
    for path in sorted(SOL_DIR.glob("*.json")):
        src = load_solutions(path)
        if src:
            sources.append(src)
    for path in beams:
        if not path.exists():
            print(f"  [beam absent, saute] {path}")
            continue
        from search.beam import read_beam_jsonl
        sources.append(read_beam_jsonl(path))
    sample, _order, problems = read_submission(SAMPLE)
    if problems:
        print(f"  [!] sample_submission: {problems[:3]}")
    else:
        sources.append(sample)
    best = merge_best(puzzles, *sources)
    save_solutions(SOL_DIR / out_name, best)
    tot = sum(len(x) for x in best.values())
    print(f"  portfolio: {len(best)} puzzles, {tot:,} instructions "
          f"({tot / max(len(best), 1):.1f}/puzzle) -> {out_name}")
    return best


def stage_shrink(puzzles, out_name="best_shrunk.json"):
    best = load_solutions(SOL_DIR / "best.json")
    print(f"  shrink sur {len(best)} programmes...")
    t0 = time.perf_counter()
    shrunk, gain = shrink_all(puzzles, best)
    save_solutions(SOL_DIR / out_name, shrunk)
    tot = sum(len(x) for x in shrunk.values())
    print(f"  shrink: -{gain:,} instructions en {time.perf_counter() - t0:.0f}s "
          f"-> {tot:,} ({tot / max(len(shrunk), 1):.1f}/puzzle)")
    return shrunk


def stage_submit(puzzles, programs, out="submission.csv"):
    write_submission(ROOT / out, puzzles, programs)
    print(f"  soumission ecrite: {out} "
          f"({sum(len(x) for x in programs.values()):,} instructions)")
    ok = validate_submission(ROOT / out, PUZZLES,
                             report_path=str(RES_DIR / "validation.csv"))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["solve", "merge", "shrink", "submit", "all"])
    ap.add_argument("--beams", nargs="*", default=[])
    ap.add_argument("--shrink-after-merge", action="store_true", default=True)
    args = ap.parse_args()
    puzzles = load_puzzles(PUZZLES)
    print(f"{len(puzzles)} puzzles reels")
    if args.stage in ("solve", "all"):
        stage_solve(puzzles)
        best = stage_merge(puzzles, [])
        stage_shrink(puzzles)
        stage_submit(puzzles, load_solutions(SOL_DIR / "best_shrunk.json"))
    elif args.stage == "merge":
        stage_merge(puzzles, [Path(b) for b in args.beams])
    elif args.stage == "shrink":
        stage_shrink(puzzles)
    elif args.stage == "submit":
        prog = (load_solutions(SOL_DIR / "best_shrunk.json")
                if (SOL_DIR / "best_shrunk.json").exists()
                else load_solutions(SOL_DIR / "best.json"))
        stage_submit(puzzles, prog)


if __name__ == "__main__":
    main()
