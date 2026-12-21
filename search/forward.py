"""
Recherche directe (phase 3) : constructions deterministes, cible par cible.

Deux strategies, de la plus simple a la plus efficace :

  binary  : double-and-add scolaire. Pour construire t on construit t // 2,
            on le double (x + x) et on ajoute 1 si t est impair. Environ
            1.5 * bits(t) instructions par cible. C'est la baseline naive.

  window  : Horner a fenetres glissantes en base 2. L'astuce propre a ce
            calculateur : multiplier par 2^s ne coute QU'UNE instruction
            quand 2^s est deja dans un registre. On lit donc les bits par
            fenetres de w bits (digits impairs < 2^w) :
                t = ((d1 * 2^s1 + d2) * 2^s2 + d3) * ...
            soit ~2 instructions par fenetre, les puissances de deux et les
            petits digits etant partages entre toutes les cibles.

Ces deux methodes ne partagent encore rien d'autre (le partage fin entre
cibles, crucial pour la famille "shared", viendra en phase 4). Elles sont
correctes par construction : toute valeur produite est dans [1, limit] et
chaque recette n'utilise que des valeurs deja definies.
"""
from __future__ import annotations

from calculator import Puzzle
from search.recipes import Recipes, compile_program

SOLVERS = {}   # nom -> fonction (Puzzle -> programme)


def strategy(name):
    """Enregistre une fonction de resolution comme strategie nommee."""
    def deco(fn):
        SOLVERS[name] = fn
        return fn
    return deco


# ---------------------------------------------------------------- baseline --
def binary(rec: Recipes, v: int):
    """Double-and-add depuis la valeur connue la plus proche vers v."""
    chain = []
    x = v
    while not rec.has(x):
        chain.append(x)
        x //= 2
    for y in reversed(chain):                   # du bas vers le haut
        h = y // 2
        t = rec.make("+", h, h)                 # y = 2 * (y // 2)
        if y & 1:
            t = rec.make("+", t, 1)             # + 1 si y impair
    return v


def power2(rec: Recipes, k: int):
    """2**k par produit de puissances plus petites (~log2(k) instructions,
    construit une seule fois et partage par toutes les cibles)."""
    v = 1 << k
    if rec.has(v):
        return v
    if k == 1:
        return rec.make("+", 1, 1)
    a, b = power2(rec, k // 2), power2(rec, k - k // 2)
    return rec.make("*", a, b)


def small(rec: Recipes, d: int):
    """Petit digit d, construit a partir de 1 et de puissances de deux."""
    if rec.has(d):
        return d
    if d < 1:
        raise ValueError(f"small() exige d >= 1, recu {d}")
    k = d.bit_length() - 1
    base = power2(rec, k) if k else 1
    rest = d - base
    if rest == 0:
        return base
    return rec.make("+", base, small(rec, rest))


@strategy("binary")
def solve_binary(p: Puzzle) -> list:
    """Baseline naive : double-and-add pour chaque cible."""
    rec = Recipes(p)
    for t in sorted(set(p.targets)):
        binary(rec, t)
    return compile_program(p, rec)


# ------------------------------------------------------------ fenetres (2) --
def window(rec: Recipes, v: int, w: int = 6):
    """Horner a fenetres glissantes en base 2 (voir docstring du module)."""
    if rec.has(v):
        return v
    bits = bin(v)[2:]
    i, segs = 0, []
    while i < len(bits):
        if bits[i] == "0":
            i += 1
            continue
        j = min(i + w, len(bits))
        while bits[j - 1] == "0":               # le digit doit finir par 1
            j -= 1
        segs.append((int(bits[i:j], 2), len(bits) - j))   # (digit, position du bit bas)
        i = j
    x = small(rec, segs[0][0])
    for (d, low), (d2, low2) in zip(segs, segs[1:]):
        shift = low - low2
        if shift:                               # x *= 2^shift en UNE instruction
            x = rec.make("*", x, power2(rec, shift))
        x = rec.make("+", x, small(rec, d2))
    if segs[-1][1]:                             # shift final
        x = rec.make("*", x, power2(rec, segs[-1][1]))
    assert x == v, (x, v)
    return x


@strategy("window")
def solve_window(p: Puzzle, w: int = 6) -> list:
    """Fenetres glissantes de w bits, puissances de deux partagees."""
    rec = Recipes(p)
    for t in sorted(set(p.targets)):
        window(rec, t, w)
    return compile_program(p, rec)
