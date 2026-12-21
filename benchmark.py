"""
Benchmark (phase 2) : mesure nos solutions contre le lower_bound.

Pour chaque puzzle du fichier :
  id, family, design_tier, n_starts, n_targets, lower_bound,
  une colonne par strategie, best (fusion), gap = best - lower_bound,
  ratio = best / lower_bound, time_s (temps de resolution cumule).

Produit results/benchmark.csv + results/summary.json et affiche un rapport :
totaux par strategie, gap global, ratio global, puzzles les plus difficiles.

Usage :
  python benchmark.py                          # practice, binary+window
  python benchmark.py --strategies binary      # une seule strategie
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

from calculator import load_puzzles
from solver import ROOT, merge_best, save_solutions, solve_all

RESULTS = ROOT / "results"


def _ratio(best, lb):
    return round(best / lb, 3) if lb else None


def run(puzzles_path, strategies, solutions_dir=None, results_dir=RESULTS,
        quiet: bool = False):
    """Resout + mesure + ecrit benchmark.csv et summary.json.

    Retourne (puzzles, best_programs, rows, summary).
    """
    puzzles = load_puzzles(puzzles_path)
    t0 = time.perf_counter()
    solved, times, failures = solve_all(puzzles, strategies)
    wall = time.perf_counter() - t0

    if solutions_dir:
        for name in strategies:
            save_solutions(Path(solutions_dir) / f"{name}.json", solved.get(name, {}))

    best = merge_best(puzzles, *solved.values())  # le plus court valide / puzzle

    rows = []
    for pid, p in puzzles.items():
        lb = p.lower_bound
        best_len = len(best[pid]) if pid in best else None
        row = {
            "id": pid,
            "family": p.family,
            "design_tier": p.design_tier,
            "n_starts": len(p.starts),
            "n_targets": len(p.new_targets),
            "lower_bound": lb,
        }
        for name in strategies:
            prog = solved.get(name, {}).get(pid)
            row[name] = len(prog) if prog is not None else ""
        row["best"] = best_len
        row["gap"] = best_len - lb if (best_len is not None and lb) else None
        row["ratio"] = _ratio(best_len, lb) if best_len is not None else None
        row["time_s"] = round(sum(times.get(n, {}).get(pid, 0) for n in strategies), 3)
        rows.append(row)

    # ---- ecriture des fichiers ------------------------------------------
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    bench_csv = results_dir / "benchmark.csv"
    with open(bench_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    def block(name):
        lens = [r[name] for r in rows if r[name] != ""]
        secs = sum(times.get(name, {}).values())
        return {
            "total": sum(lens),
            "mean": round(sum(lens) / max(len(lens), 1), 1),
            "max": max(lens) if lens else None,
            "seconds": round(secs, 1),
            "failures": sum(1 for f in failures if f[0] == name),
        }

    lb_total = sum(r["lower_bound"] or 0 for r in rows)
    best_total = sum(r["best"] or 0 for r in rows)
    ratios = [r["ratio"] for r in rows if r["ratio"] is not None]
    fams = {}
    for r in rows:
        fams.setdefault(r["family"], []).append(r)
    summary = {
        "puzzles_file": str(puzzles_path),
        "n_puzzles": len(rows),
        "strategies": {n: block(n) for n in strategies},
        "best": {
            "total": best_total,
            "sum_lower_bound": lb_total,
            "total_gap": best_total - lb_total,
            "global_ratio": round(best_total / lb_total, 2) if lb_total else None,
            "mean_ratio": round(sum(ratios) / max(len(ratios), 1), 2),
            "worst_ratio": max(ratios) if ratios else None,
            "solve_seconds": round(wall, 1),
        },
        "families": {
            fam: {
                "n": len(rs),
                "best_total": sum(r["best"] or 0 for r in rs),
                "lower_bound_total": sum(r["lower_bound"] or 0 for r in rs),
                "mean_ratio": round(
                    sum(r["ratio"] or 0 for r in rs) / max(len(rs), 1), 2),
            }
            for fam, rs in sorted(fams.items())
        },
        "hardest_by_gap": [
            {k: r[k] for k in ("id", "family", "n_targets", "lower_bound",
                               "best", "gap", "ratio")}
            for r in sorted(rows, key=lambda r: -(r["gap"] or 0))[:10]
        ],
        "hardest_by_ratio": [
            {k: r[k] for k in ("id", "family", "n_targets", "lower_bound",
                               "best", "gap", "ratio")}
            for r in sorted(rows, key=lambda r: -(r["ratio"] or 0))[:10]
        ],
        "failures": [list(f) for f in failures],
    }
    with open(results_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    if not quiet:
        print(f"== Benchmark : {len(rows)} puzzles, strategies={strategies} ==")
        for n in strategies:
            b = summary["strategies"][n]
            print(f"  {n:>10}: total {b['total']:>9,} | moyen {b['mean']:>7.1f} "
                  f"| max {b['max']:>5} | {b['seconds']:>5.1f}s | echecs {b['failures']}")
        b = summary["best"]
        print(f"  {'BEST':>10}: total {b['total']:>9,} | lower_bound somme "
              f"{b['sum_lower_bound']:,} | gap {b['total_gap']:,} "
              f"| ratio global x{b['global_ratio']} | ratio moyen x{b['mean_ratio']}")
        print(f"  familles  : " +
              ", ".join(f"{fam} x{d['mean_ratio']}" for fam, d in summary["families"].items()))
        print(f"  fichiers  : {bench_csv} | {results_dir / 'summary.json'}")
    return puzzles, best, rows, summary


def main():
    ap = argparse.ArgumentParser(description="Benchmark lower_bound vs solveur.")
    ap.add_argument("--puzzles", default=str(ROOT / "data" / "practice_puzzles.csv"))
    ap.add_argument("--strategies", default="binary,window")
    ap.add_argument("--results-dir", default=str(RESULTS))
    args = ap.parse_args()
    names = [s.strip() for s in args.strategies.split(",") if s.strip()]
    run(args.puzzles, names, results_dir=args.results_dir)


if __name__ == "__main__":
    main()
