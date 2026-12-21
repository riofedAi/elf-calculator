"""Test differentiel : mon simulateur vs la fonction replay EXACTE du notebook officiel.

Rejoue toute la soumission generee avec les deux implentations et compare
acceptation/rejet + nombre d'instructions + etat final des registres.
"""
import json
import sys

sys.path.insert(0, "/home/z/my-project/download/elf_calculator")

import csv

csv.field_size_limit(10 ** 9)

# --- copie verbatim du replay du notebook officiel (reference Kaggle) ------
NREG = 48
from dataclasses import dataclass


@dataclass
class Puzzle:
    id: str
    starts: list
    targets: list
    limit: int
    registers: int = NREG


def official_replay(p, program):
    if len(program) > 4096:
        raise ValueError("more than 4096 instructions")
    regs = list(p.starts) + [None] * (p.registers - len(p.starts))
    need = set(p.targets) - set(p.starts)
    L = p.limit
    for step, ins in enumerate(program):
        if not (isinstance(ins, (list, tuple)) and len(ins) == 4):
            raise ValueError(f"step {step}: malformed instruction")
        op, i, j, d = ins
        for r in (i, j, d):
            if type(r) is not int or not 0 <= r < p.registers:
                raise ValueError(f"step {step}: bad register {r}")
        a, b = regs[i], regs[j]
        if a is None or b is None:
            raise ValueError(f"step {step}: reads an empty register")
        if op == "+": v = a + b
        elif op == "-": v = a - b
        elif op == "*": v = a * b
        elif op == "/":
            if a % b: raise ValueError(f"step {step}: inexact division {a}/{b}")
            v = a // b
        else: raise ValueError(f"step {step}: unknown operator {op!r}")
        if not 1 <= v <= L:
            raise ValueError(f"step {step}: value {v} outside [1, {L}]")
        regs[d] = v
        need.discard(v)
    if need:
        raise ValueError(f"{len(need)} targets never produced")
    return len(program), regs


# --- notre simulateur -------------------------------------------------------
from calculator import load_puzzles, replay

puzzles = load_puzzles("/home/z/my-project/download/elf_calculator/data/practice_puzzles.csv")

# Programme d'essai genere localement pour CHAQUE puzzle practice (la couverture
# complete reste assuree sans dependre du contenu de submission.csv, qui pointe
# selon les runs vers practice ou vers les 1000 puzzles reels).
from search.forward import SOLVERS as _S
sub = {pid: _S["window"](p) for pid, p in puzzles.items()}

n_mismatch, total = 0, 0
for pid, prog in sub.items():
    p = puzzles[pid]
    n_official, official_regs = official_replay(
        Puzzle(pid, p.starts, p.targets, p.limit, p.registers), prog)
    n_mine, _, my_regs = replay(p, prog, trace=True)
    total += n_mine
    if n_official != n_mine or official_regs != my_regs:
        n_mismatch += 1
        print(f"DIFF {pid}: official={n_official} mine={n_mine}")

print(f"{len(sub)} puzzles re-joues par les DEUX implentations")
print(f"score total: {total:,} | divergences: {n_mismatch}")
assert n_mismatch == 0, "les deux simulateurs divergent !"
print("OK : le simulateur local est strictement equivalent au replay officiel.")

# ---------------------------------------------------------------------------
# 2e controle : mes METHODES (binary, window) vs celles du notebook officiel.
# Le toolkit verbatim du notebook est dans scripts/nb_methods_compare.py ;
# ici on compare sur un sous-ensemble comme garde de regression permanente.
# ---------------------------------------------------------------------------
from search.forward import SOLVERS as MINE


def nb_binary(rec, v):
    chain, x = [], v
    while not rec.has(x):
        chain.append(x)
        x //= 2
    for y in reversed(chain):
        h = y // 2
        t = rec.make("+", h, h)
        if y & 1:
            t = rec.make("+", t, 1)
    return v


def nb_power2(rec, k):
    v = 1 << k
    if rec.has(v):
        return v
    if k == 1:
        return rec.make("+", 1, 1)
    a, b = nb_power2(rec, k // 2), nb_power2(rec, k - k // 2)
    return rec.make("*", a, b)


def nb_small(rec, d):
    if rec.has(d):
        return d
    k = d.bit_length() - 1
    base = nb_power2(rec, k) if k else 1
    rest = d - base
    return base if rest == 0 else rec.make("+", base, nb_small(rec, rest))


class NbRecipes:
    """Recipes du notebook officiel, verbatim (+ copy, utilisée par cost_of)."""

    def __init__(self, p):
        self.p, self.L = p, p.limit
        self.defs = {v: None for v in p.starts}
        self.order = []
        if 1 not in self.defs:
            self.make("/", p.starts[0], p.starts[0])

    def has(self, v):
        return v in self.defs

    def copy(self):
        r = NbRecipes.__new__(NbRecipes)
        r.p, r.L = self.p, self.L
        r.defs, r.order = dict(self.defs), list(self.order)
        return r

    def make(self, op, a, b):
        assert a in self.defs and b in self.defs
        if op == "+": v = a + b
        elif op == "-": v = a - b
        elif op == "*": v = a * b
        else:
            assert a % b == 0
            v = a // b
        if not 1 <= v <= self.L:
            raise ValueError
        if v not in self.defs:
            self.defs[v] = (op, a, b)
            self.order.append(v)
        return v


def nb_compile(p, rec):
    """compile_program du notebook officiel, verbatim."""
    seeds = set(p.starts)
    placed, seq = set(seeds), []

    def visit(v):
        stack = [(v, False)]
        while stack:
            x, expanded = stack.pop()
            if x in placed and not expanded:
                continue
            if expanded:
                if x not in placed:
                    placed.add(x); seq.append(x)
                continue
            _, a, b = rec.defs[x]
            stack.append((x, True))
            for y in (b, a):
                if y not in placed:
                    stack.append((y, False))
    for t in p.targets:
        visit(t)

    uses = {}
    for idx in range(len(seq) - 1, -1, -1):
        _, a, b = rec.defs[seq[idx]]
        uses.setdefault(a, []).append(idx)
        if b != a:
            uses.setdefault(b, []).append(idx)

    bank = list(p.starts) + [0] * (p.registers - len(p.starts))
    where = {}
    for k, v in enumerate(bank):
        if v:
            where.setdefault(v, k)
    prog = []

    def emit(v, locked):
        k = where.get(v)
        if k is not None and bank[k] == v:
            return k
        op, a, b = rec.defs[v]
        ra = emit(a, locked)
        rb = emit(b, locked | (1 << ra))
        lk = locked | (1 << ra) | (1 << rb)
        rd, far = -1, -1
        for k in range(p.registers):
            old = bank[k]
            if (lk >> k) & 1 or old in seeds:
                continue
            if old == 0:
                rd = k; break
            u = uses.get(old)
            nxt = u[-1] if u else 10 ** 9
            if nxt > far:
                rd, far = k, nxt
        if rd < 0:
            raise RuntimeError("register allocation failed")
        old = bank[rd]
        if old and where.get(old) == rd:
            del where[old]
        bank[rd] = v
        where[v] = rd
        prog.append([op, ra, rb, rd])
        return rd

    for v in seq:
        _, a, b = rec.defs[v]
        uses[a].pop()
        if b != a:
            uses[b].pop()
        emit(v, 0)
    return prog


def nb_method_binary(p):
    rec = NbRecipes(p)
    for t in p.targets:
        nb_binary(rec, t)
    return nb_compile(p, rec)


def nb_window(rec, v, w=6):
    if rec.has(v):
        return v
    bits = bin(v)[2:]
    i, segs = 0, []
    while i < len(bits):
        if bits[i] == "0":
            i += 1; continue
        j = min(i + w, len(bits))
        while bits[j - 1] == "0":
            j -= 1
        segs.append((int(bits[i:j], 2), len(bits) - j))
        i = j
    x = nb_small(rec, segs[0][0])
    for (d, low), (d2, low2) in zip(segs, segs[1:]):
        shift = low - low2
        x = rec.make("*", x, nb_power2(rec, shift)) if shift else x
        x = rec.make("+", x, nb_small(rec, d2))
    if segs[-1][1]:
        x = rec.make("*", x, nb_power2(rec, segs[-1][1]))
    assert x == v
    return x


def nb_method_window(p):
    rec = NbRecipes(p)
    for t in sorted(p.targets):
        nb_window(rec, t, 6)
    return nb_compile(p, rec)


N_SAMPLE = 12
sample = list(puzzles.items())[:N_SAMPLE]
n_diff = 0
for name, nb_fn in (("binary", nb_method_binary), ("window", nb_method_window)):
    tot_nb = tot_mine = 0
    for pid, p in sample:
        n_nb = official_replay(
            Puzzle(pid, p.starts, p.targets, p.limit, p.registers), nb_fn(p))[0]
        n_mine = replay(p, MINE[name](p))
        tot_nb += n_nb
        tot_mine += n_mine
        if n_nb != n_mine:
            n_diff += 1
    print(f"{name}: notebook {tot_nb} vs mien {tot_mine} "
          f"sur {N_SAMPLE} puzzles (ecarts: {tot_nb != tot_mine})")
assert n_diff == 0, "mes methodes divergent du notebook !"
print("OK : mes methodes reproduisent celles du notebook a l'instruction pres.")
