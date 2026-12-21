"""
Tests du solveur (phase 3) et du pipeline soumission.

Verifie que :
  - les strategies binary et window produisent des programmes VALIDES
    (rejoues par le simulateur officiel) sur le toy et sur les premiers
    puzzles d'entrainement ;
  - window est bien plus court que binary sur les vrais puzzles ;
  - merge_best garde le plus court programme VALIDE et ignore l'illegal ;
  - la boucle write_submission -> read_submission -> replay est fidele
    (echappement CSV + JSON compact) ;
  - le compilateur registres tient en 48 registres meme avec beaucoup de
    valeurs de depart.

Lancement : python tests/test_solver.py   (ou pytest)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calculator import Puzzle, load_puzzles, replay
from search.forward import SOLVERS
from search.recipes import Recipes, compile_program
from solver import merge_best, solve_puzzle
from submission import write_submission
from validator import read_submission

PRACTICE = Path(__file__).resolve().parents[1] / "data" / "practice_puzzles.csv"


def test_strategies_registry():
    assert {"binary", "window"} <= set(SOLVERS)


def test_compile_program_toy_matches_handmade():
    """Recettes manuelles -> meme longueur que l'exemple officiel (4 instr)."""
    p = Puzzle("toy", [3], [5, 8], 9)
    rec = Recipes(p)                        # cree 1 = 3/3
    two = rec.make("-", p.starts[0], 1)     # 2 = 3 - 1
    five = rec.make("+", p.starts[0], two)  # 5 = 3 + 2
    rec.make("+", five, p.starts[0])        # 8 = 5 + 3
    prog = compile_program(p, rec)
    assert replay(p, prog) == len(prog)
    assert len(prog) == 4                   # 1, 2, 5, 8 : optimal (1 val / instr)


def test_solve_unknown_strategy_message():
    p = Puzzle("t", [3], [1], 9)
    try:
        solve_puzzle(p, "nope")
    except KeyError as e:
        assert "strategie inconnue" in str(e)
    else:
        raise AssertionError("KeyError attendu")


def test_practice_subset_valid_and_window_better():
    puzzles = load_puzzles(PRACTICE)
    subset = dict(list(puzzles.items())[:5])
    tot = {"binary": 0, "window": 0}
    for name in tot:
        for pid, p in subset.items():
            prog = SOLVERS[name](p)
            n = replay(p, prog)             # invariant de correction
            assert n == len(prog)
            assert n <= 4096
            tot[name] += n
    assert tot["window"] < tot["binary"], (tot, "window doit dominer binary")


def test_many_starts_fits_48_registers():
    """Beaucoup de valeurs de depart (40/48) : l'allocation doit rester
    correcte. NB : le compilateur ne ecrase jamais les registres de depart,
    donc s'il reste moins de ~8 registres libres la construction echoue —
    les puzzles reels ont 2 a 5 valeurs de depart."""
    p = Puzzle("wide", list(range(2, 42)), [2000, 3001], 100000)
    for name in ("binary", "window"):
        prog = SOLVERS[name](p)
        assert replay(p, prog) == len(prog)


def test_merge_best_keeps_shortest_valid():
    p = Puzzle("m", [3], [12], 100)
    good_short = [["+", 0, 0, 1], ["+", 1, 1, 1]]               # 6, 12 : 2 instr
    good_long = [["/", 0, 0, 1], ["+", 1, 0, 2], ["*", 0, 2, 2]]  # 1, 4, 12
    bad = [["+", 0, 0, 1]]                                       # 6 seul : 12 manquant
    best = merge_best({"m": p}, {"m": good_long}, {"m": bad}, {"m": good_short})
    assert best == {"m": good_short}


def test_merge_ignores_unknown_pid():
    p = Puzzle("m", [3], [12], 100)
    prog = [["+", 0, 0, 1], ["+", 1, 1, 1]]
    assert merge_best({"m": p}, {"autre": prog}) == {}


def test_submission_roundtrip():
    """write_submission -> read_submission -> replay : fidele."""
    puzzles = load_puzzles(PRACTICE)
    subset = {pid: puzzles[pid] for pid in list(puzzles)[:3]}
    programs = {pid: SOLVERS["window"](p) for pid, p in subset.items()}
    tmp = Path(__file__).parent / "_tmp_sub.csv"
    write_submission(tmp, subset, programs)
    reread, order, problems = read_submission(tmp)
    assert not problems
    assert order == list(subset)                 # ordre du fichier preserve
    for pid, prog in reread.items():
        assert prog == programs[pid]             # JSON/CSV sans perte
        assert replay(subset[pid], prog) == len(prog)
    lines = tmp.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "id,program"              # header exact
    assert len(lines) == 4                       # chaque id une seule fois
    tmp.unlink()


def test_submission_rejects_incomplete():
    puzzles = {"a": Puzzle("a", [3], [12], 100)}
    try:
        write_submission(Path(__file__).parent / "_tmp_bad.csv", puzzles, {})
    except ValueError as e:
        assert "pas de programme" in str(e)
    else:
        raise AssertionError("ValueError attendu")


def run_all():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests solveur/pipeline : tous passent.")
    return len(tests)


if __name__ == "__main__":
    run_all()
