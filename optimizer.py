"""
Post-optimiseur exact (etape 5 du notebook officiel) : shrink + dce.

shrink() revisite chaque instruction d'un programme FINI : « la meme valeur
peut-elle etre produite par une autre operation unique sur les registres
disponibles a cet instant ? » Si le basculement rend une instruction
anterieure inutile, l'elimination de code mort (dce) la supprime. Les valeurs
ne changent JAMAIS, donc le programme reste valide par construction — et il
est de toute facon rejoue par l'appelant (invariant du projet).

Port fidele de _states/_essential/dce/shrink du notebook officiel (cell 23).
"""
from __future__ import annotations

from calculator import Puzzle


def _states(p: Puzzle, prog):
    """Rejoue prog ; retourne (etat des registres AVANT chaque instruction,
    valeur produite par chaque instruction)."""
    regs = list(p.starts) + [None] * (p.registers - len(p.starts))
    before, vals = [], []
    for op, i, j, d in prog:
        before.append(list(regs))
        a, b = regs[i], regs[j]
        v = (a + b if op == "+" else a - b if op == "-" else
             a * b if op == "*" else a // b)
        regs[d] = v
        vals.append(v)
    return before, vals


def _essential(p: Puzzle, vals):
    """Indices des instructions dont le resultat est la premiere apparition
    d'une cible (le minimum vital pour couvrir les cibles)."""
    seen = set(p.starts)
    tg = set(p.targets)
    ess = set()
    for k, v in enumerate(vals):
        if v in tg and v not in seen:
            ess.add(k)
        seen.add(v)
    return ess


def dce(p: Puzzle, prog, ess=None):
    """Elimination de code mort au niveau registre : supprime les instructions
    dont le resultat n'est jamais relu (avant ecrasement) et qui ne sont pas
    la premiere apparition d'une cible."""
    if ess is None:
        ess = _essential(p, _states(p, prog)[1])
    live, keep = set(), []
    for k in range(len(prog) - 1, -1, -1):
        op, i, j, d = prog[k]
        if k in ess or d in live:
            keep.append(k)
            live.discard(d)
            live.add(i)
            live.add(j)
    keep.reverse()
    return [prog[k] for k in keep]


def shrink(p: Puzzle, prog, max_rounds: int = 50):
    """Passe de reecriture exacte : remplace chaque instruction par une autre
    operation a un operande pres produisant la MEME valeur, si (et seulement
    si) le dce qui suit raccourcit le programme. Boucle tant que ça progresse."""
    prog = dce(p, [list(x) for x in prog])
    for _ in range(max_rounds):
        before, vals = _states(p, prog)
        ess = _essential(p, vals)
        improved = False
        for k in range(len(prog) - 1, -1, -1):
            v = vals[k]
            regs = before[k]
            where = {}
            for r, x in enumerate(regs):
                if x is not None:
                    where.setdefault(x, r)
            cur = prog[k]
            alts = []
            for ra, a in enumerate(regs):
                if a is None:
                    continue
                for op, b, first in (("+", v - a, True), ("-", a - v, True),
                                     ("-", v + a, False),
                                     ("*", v // a if v % a == 0 else -1, True),
                                     ("/", a // v if a % v == 0 else -1, True),
                                     ("/", v * a, False)):
                    rb = where.get(b)
                    if rb is None:
                        continue
                    ins = [op, ra, rb, cur[3]] if first else [op, rb, ra, cur[3]]
                    if ins != cur:
                        alts.append(ins)
            for ins in alts:
                trial = prog[:k] + [ins] + prog[k + 1:]
                t2 = dce(p, trial, ess)
                if len(t2) < len(prog):
                    prog = t2
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break
    return prog


def shrink_all(puzzles, programs, validate=True, log_every=100):
    """Applique shrink a chaque programme ; garde le plus court (avant/apres),
    rejoue le resultat (invariant). Retourne (programmes, total_gain)."""
    from calculator import replay
    out, gain = {}, 0
    for k, (pid, prog) in enumerate(programs.items(), start=1):
        p = puzzles[pid]
        s = shrink(p, prog)
        if len(s) < len(prog):
            if validate:
                replay(p, s)                # jamais retenu sans validation
            gain += len(prog) - len(s)
            out[pid] = s
        else:
            out[pid] = prog
        if k % log_every == 0:
            print(f"  shrink {k}/{len(programs)} | gain cumule {gain:,}", flush=True)
    return out, gain
