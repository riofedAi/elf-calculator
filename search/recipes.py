"""
Niveau "recettes" : separer QUOI calculer de OU le stocker.

Une recette est un dictionnaire value -> (op, a, b) signifiant « v = a op b ».
Les valeurs de depart ont la recette None. Toute methode de resolution
n'ecrit que des recettes ; le compilateur ci-dessous les transforme en un
programme concret pour les 48 registres.

Le compilateur emet les valeurs dans l'ordre topologique (DFS depuis chaque
cible). Quand tous les registres sont pleins, il ecrase la valeur dont la
prochaine utilisation est la plus lointaine (regle de Belady, politique de
cache optimale). Si une valeur ecrasee redevient utile, elle est reconstruite
depuis sa recette. Les valeurs de depart ne sont jamais ecrasees, donc une
reconstruction peut toujours redescendre jusqu'a elles.

Meme algorithme que le compilateur du notebook officiel, nettoye et documente.
"""
from __future__ import annotations

from calculator import Puzzle


class Recipes:
    """« Quoi calculer » : chaque valeur a une recette v = a op b.

    Les registres sont geres plus tard par compile_program : une methode de
    resolution ne décide jamais où stocker quoi.
    """

    def __init__(self, p: Puzzle):
        self.p = p
        self.L = p.limit
        self.defs = {v: None for v in p.starts}   # value -> (op, a, b) ; None = donnee
        self.order = []                           # valeurs nouvelles, ordre de creation
        if len(p.starts) == 0:
            raise ValueError("un puzzle sans valeur de depart n'est pas resoluble")
        if 1 not in self.defs:
            # 1 = s0 / s0 : la seule constante gratuitement disponible (1 instruction)
            self.make("/", p.starts[0], p.starts[0])

    def has(self, v) -> bool:
        return v in self.defs

    def make(self, op, a, b):
        """Declare la recette v = a op b ; retourne v sans doublon."""
        assert a in self.defs and b in self.defs, (op, a, b)
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        elif op == "/":
            assert a % b == 0, (a, b)
            v = a // b
        else:
            raise ValueError(f"operateur inconnu {op!r}")
        if not 1 <= v <= self.L:
            raise ValueError(f"{a}{op}{b}={v} hors de [1, {self.L}]")
        if v not in self.defs:
            self.defs[v] = (op, a, b)
            self.order.append(v)
        return v

    def copy(self) -> "Recipes":
        r = Recipes.__new__(Recipes)
        r.p, r.L = self.p, self.L
        r.defs, r.order = dict(self.defs), list(self.order)
        return r


def compile_program(p: Puzzle, rec: Recipes, targets=None) -> list:
    """Transforme les recettes en programme concret pour les 48 registres.

    Valeurs emises dans l'ordre de dependance (DFS depuis chaque cible, une
    seule fois chacune). Allocation de Belady : on ecrase la valeur dont la
    prochaine utilisation est la plus lointaine ; si elle redevient utile,
    elle est reconstruite depuis sa recette. Leve RuntimeError si l'allocation
    echoue (jamais observe avec <= 10 valeurs de depart et ces methodes).
    """
    targets = sorted(set(targets)) if targets is not None else sorted(set(p.targets))
    seeds = set(p.starts)
    placed = set(seeds)
    seq = []                                    # valeurs dans l'ordre d'emission

    def visit(v):                               # DFS iteratif -> ordre topologique
        stack = [(v, False)]
        while stack:
            x, expanded = stack.pop()
            if expanded:
                if x not in placed:
                    placed.add(x)
                    seq.append(x)
                continue
            if x in placed:
                continue
            _, a, b = rec.defs[x]
            stack.append((x, True))
            for y in (b, a):
                if y not in placed:
                    stack.append((y, False))

    for t in targets:
        visit(t)

    # uses[v] = indices d'utilisation de v comme operande, ordre decroissant.
    uses = {}
    for idx in range(len(seq) - 1, -1, -1):
        _, a, b = rec.defs[seq[idx]]
        uses.setdefault(a, []).append(idx)
        if b != a:
            uses.setdefault(b, []).append(idx)

    bank = list(p.starts) + [0] * (p.registers - len(p.starts))
    where = {}                                  # value -> registre
    for k, v in enumerate(bank):
        if v:
            where.setdefault(v, k)
    prog = []

    def emit(v, locked):
        """Assure que v est dans un registre ; retourne son numero."""
        k = where.get(v)
        if k is not None and bank[k] == v:
            return k
        op, a, b = rec.defs[v]
        ra = emit(a, locked)
        rb = emit(b, locked | (1 << ra))
        lk = locked | (1 << ra) | (1 << rb)     # registres a ne pas ecraser
        rd, far = -1, -1
        for k in range(p.registers):
            old = bank[k]
            if (lk >> k) & 1 or old in seeds:
                continue
            if old == 0:                        # registre vide : on le prend
                rd = k
                break
            u = uses.get(old)
            nxt = u[-1] if u else 10 ** 9       # prochaine utilisation (ou jamais)
            if nxt > far:                       # Belady : ecraser le plus loin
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

    for v in seq:                               # consomme les utilisations au fil
        _, a, b = rec.defs[v]
        uses[a].pop()
        if b != a:
            uses[b].pop()
        emit(v, 0)
    return prog
