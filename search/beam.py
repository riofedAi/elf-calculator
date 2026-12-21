"""
Runner du moteur beam search C++ (Tony Li via konbu17, Apache 2.0, notebook officiel).

Chaque puzzle est resolu par un sous-processus ./beam (1 thread C++ chacun),
le parallellisme vient du pool de workers. Resultats ECRITS EN INCREMENTAL
dans un JSONL (une ligne {"id", "n", "program"} par puzzle des qu'il est
termine et VALIDE par replay) : le run est resume de n'importe ou, et une
interruption ne perd que le puzzle en cours.

Chaque programme est rejoue par le simulateur officiel avant d'etre ecrit —
le JSONL ne contient que des programmes valides.

Usage :
  python -m search.beam --puzzles data/puzzles.csv --args "3,0.18,52,56,22" \
      --out results/beam_w3.jsonl --workers 2
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from calculator import RuleViolation, load_puzzles, replay

ROOT = Path(__file__).resolve().parent.parent
BEAM_BIN = Path(__file__).resolve().parent / "beam"
DEFAULT_ARGS = "3,0.18,52,56,22"          # reglage 1 du notebook officiel


def beam_solve(pid: str, p, args: list[str], timeout: int):
    """Resout un puzzle via le binaire C++ ; retourne (pid, programme|None, msg)."""
    line = " ".join(map(str, (pid, p.limit, len(p.starts), len(p.targets),
                              *p.starts, *sorted(p.targets))))
    try:
        r = subprocess.run([str(BEAM_BIN), *args], input=line, text=True,
                           capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return pid, None, "timeout"
    if r.returncode != 0 or not r.stdout:
        return pid, None, (r.stderr or "sortie vide").strip()[:200]
    try:
        prog = json.loads(r.stdout.split(" ", 1)[1])
    except (IndexError, json.JSONDecodeError) as e:
        return pid, None, f"sortie illisible: {e}"
    try:
        n = replay(p, prog)                 # invariant : rien d'illegal ne sort
    except RuleViolation as e:
        return pid, None, f"replay rejette: {e}"
    return pid, prog, None


def load_done(out_path: Path) -> set:
    """Ids deja presents dans le JSONL (reprise de run)."""
    done = set()
    if out_path.exists():
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                try:
                    done.add(json.loads(line)["id"])
                except (json.JSONDecodeError, KeyError):
                    continue
    return done


def run_beam(puzzles, args: list[str], out_path, workers: int = 2,
             timeout: int = 300, log_every: int = 100) -> dict:
    """Resout tous les puzzles (moins ceux deja faits), ecrit le JSONL en direct."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(out_path)
    todo = [pid for pid in puzzles if pid not in done]
    t0 = time.time()
    n_ok, n_fail, tot = 0, 0, 0
    with open(out_path, "a", encoding="utf-8") as fout:
        with ThreadPoolExecutor(workers) as ex:
            futs = {ex.submit(beam_solve, pid, puzzles[pid], args, timeout): pid
                    for pid in todo}
            for k, fut in enumerate(as_completed(futs), start=1):
                pid, prog, err = fut.result()
                if prog is None:
                    n_fail += 1
                    print(f"  [!] {pid}: {err}", flush=True)
                    continue
                n_ok += 1
                tot += len(prog)
                fout.write(json.dumps({"id": pid, "n": len(prog),
                                       "program": prog}, separators=(",", ":")) + "\n")
                if k % log_every == 0 or k == len(todo):
                    dt = time.time() - t0
                    eta = dt / k * (len(todo) - k)
                    print(f"  {k}/{len(todo)} puzzles | {tot:,} instr | "
                          f"{dt:.0f}s ecoules, ~{eta:.0f}s restants", flush=True)
                fout.flush()
    print(f"beam {args}: {n_ok} valides ({tot:,} instr), {n_fail} echecs, "
          f"{time.time() - t0:.0f}s -> {out_path}", flush=True)
    return {"n_ok": n_ok, "n_fail": n_fail, "total": tot}


def read_beam_jsonl(path) -> dict:
    """Charge un JSONL de beam -> {pid: programme}."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
                out[d["id"]] = d["program"]
            except (json.JSONDecodeError, KeyError):
                continue
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=str(ROOT / "data" / "puzzles.csv"))
    ap.add_argument("--args", default=DEFAULT_ARGS,
                    help="width,alpha,N_DONE,N_RECENT,INDEX_BITS")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()
    puzzles = load_puzzles(args.puzzles)
    targs = [a.strip() for a in args.args.split(",")]
    run_beam(puzzles, targs, args.out, args.workers, args.timeout)


if __name__ == "__main__":
    main()
