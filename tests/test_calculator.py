"""
Tests du simulateur officiel (calculator.replay) — phase 1.

Chaque test verifie une regle du juge : cas valides (exemple du play de
donnees, ecrasement de registre, cible gratuite) et cas illegaux (registre
vide, division inexacte, valeur hors [1, limit], operateur inconnu, indices
invalides, instruction malformee, cible manquante, > 4096 instructions).

Lancement : python tests/test_calculator.py   (ou pytest)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calculator import Puzzle, RuleViolation, replay


def expect_violation(p, prog, frag=None):
    try:
        replay(p, prog)
    except RuleViolation as e:
        if frag:
            assert frag in str(e), f"message inattendu: {e}"
        return e
    raise AssertionError(f"programme illegalement accepte: {prog}")


def test_toy_example_official():
    """Exemple de la page de donnees : [3] -> 1, 2, 5, 8, limite 9, score 4."""
    p = Puzzle("toy", [3], [1, 2, 5, 8], 9)
    prog = [["/", 0, 0, 1], ["-", 0, 1, 2], ["+", 0, 2, 3], ["+", 0, 3, 4]]
    assert replay(p, prog) == 4
    n, steps, regs = replay(p, prog, trace=True)
    assert [s[5] for s in steps] == [1, 2, 5, 8]
    assert regs[:5] == [3, 1, 2, 5, 8]           # R0..R4


def test_toy_solution_of_solver_is_valid():
    """La meme instance resolvee par nos strategies doit passer le juge."""
    from search.forward import SOLVERS
    p = Puzzle("toy", [3], [1, 2, 5, 8], 9)
    for name in ("binary", "window"):
        prog = SOLVERS[name](p)
        assert replay(p, prog) == len(prog)
        assert len(prog) <= 6, (name, prog)


def test_target_equal_to_start_is_free():
    p = Puzzle("free", [3], [3], 9)
    assert replay(p, []) == 0                     # programme vide valide


def test_targets_covered_via_instructions():
    p = Puzzle("cov", [3], [6, 12], 100)
    prog = [["+", 0, 0, 1], ["+", 1, 1, 1]]      # 6 puis 12
    assert replay(p, prog) == 2


def test_target_hit_then_register_overwritten():
    """Une cible produite puis ecrasee compte quand meme."""
    p = Puzzle("ovr", [3], [6, 36], 1000)
    prog = [["+", 0, 0, 1], ["*", 1, 1, 1]]      # R1: 6 puis 6*6=36
    assert replay(p, prog) == 2                   # les 2 cibles produites


def test_overwrite_start_register_allowed():
    """Ecraser un registre de depart est legal (le juge l'accepte)."""
    p = Puzzle("ow", [3], [6], 100)
    assert replay(p, [["+", 0, 0, 0]]) == 1       # R0 = 6


def test_read_empty_register():
    p = Puzzle("e", [3], [3], 9)
    expect_violation(p, [["+", 1, 0, 1]], "empty register")


def test_inexact_division():
    p = Puzzle("d", [3], [1], 9)
    prog = [["+", 0, 0, 1], ["/", 0, 1, 2]]       # 3 / 6 inexact
    expect_violation(p, prog, "inexact division")


def test_value_zero_rejected():
    p = Puzzle("z", [3], [1], 9)
    expect_violation(p, [["-", 0, 0, 1]], "outside")


def test_value_negative_rejected():
    p = Puzzle("neg", [3, 5], [1], 9)
    expect_violation(p, [["-", 0, 1, 1]], "outside")


def test_value_above_limit_rejected():
    p = Puzzle("lim", [3], [9], 9)
    expect_violation(p, [["*", 0, 0, 1], ["+", 1, 0, 2]], "outside")  # 12 > 9


def test_value_at_limit_accepted():
    p = Puzzle("lim2", [3], [9], 9)
    assert replay(p, [["*", 0, 0, 1]]) == 1       # 9 <= 9


def test_unknown_operator():
    p = Puzzle("u", [3], [1], 9)
    expect_violation(p, [["%", 0, 0, 1]], "unknown operator")
    expect_violation(p, [[1, 0, 0, 1]], "unknown operator")


def test_bad_register_indices():
    p = Puzzle("r", [3], [1], 9)
    expect_violation(p, [["+", 0, 0, 48]], "bad register")
    expect_violation(p, [["+", -1, 0, 1]], "bad register")
    expect_violation(p, [["+", "0", 0, 1]], "bad register")
    expect_violation(p, [["+", True, 0, 1]], "bad register")   # bool != int
    expect_violation(p, [["+", 0.0, 0, 1]], "bad register")


def test_malformed_instruction():
    p = Puzzle("m", [3], [1], 9)
    expect_violation(p, [["+", 0, 0]], "malformed")
    expect_violation(p, [["+", 0, 0, 1, 4]], "malformed")
    expect_violation(p, [["+", 0, 0, 1, "x"]], "malformed")
    expect_violation(p, ["++"], "malformed")
    expect_violation(p, [42], "malformed")
    assert replay(Puzzle("m", [3], [6], 9), [("+", 0, 0, 1)]) == 1  # tuple accepte


def test_missing_target():
    p = Puzzle("mt", [3], [1, 7], 9)
    prog = [["/", 0, 0, 1]]                       # 1 produit, 7 jamais
    expect_violation(p, prog, "targets never produced")


def test_instruction_cap_4096():
    p = Puzzle("cap", [3], [1], 9)
    ok = [["/", 0, 0, 1]] * 4096
    assert replay(p, ok) == 4096
    expect_violation(p, ok + [["/", 0, 0, 1]], "more than 4096")


def test_division_exact_ok():
    p = Puzzle("dx", [3, 6], [1, 2], 9)
    prog = [["/", 1, 0, 1], ["/", 0, 0, 2]]      # 6/3=2 puis 3/3=1
    assert replay(p, prog) == 2


def test_same_register_twice():
    """R op R est legal (R/R=1, R+R=2R) — l'exemple du toy l'utilise."""
    p = Puzzle("dup", [7], [1, 14], 100)
    prog = [["/", 0, 0, 1], ["+", 0, 0, 2]]
    assert replay(p, prog) == 2


def run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)} tests simulateur : tous passent.")
    return len(tests)


if __name__ == "__main__":
    run_all()
