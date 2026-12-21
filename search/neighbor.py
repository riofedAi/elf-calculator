"""
Methode "reuse neighbours" (phase 4 / etape 3 du notebook officiel).

Gourmande mais partageante : pour chaque cible (ordre croissant), on compare
plusieurs plans et on garde celui qui ajoute le moins de NOUVELLES valeurs :

  1. construire t de toutes pieces avec window(w) ;
  2. t = u ± r    : u deja construit et proche de t, seul le residu r est nouveau ;
  3. t = u · m ± r : un grand u deja construit sert de radix, m et r via window.

cost_of() essaie chaque plan sur une COPIE des recettes et compte ce qu'il
ajouterait — aucune decision n'abime l'etat courant. C'est cette methode qui
fait s'effondrer la famille "shared" a 1-3 instructions par cible.

Port fidele de method_neighbour du notebook officiel (cell 13), nettoye :
meme logique, memes Hyper-parametres par defaut (w=6, k_near=6).
"""
from __future__ import annotations

from calculator import Puzzle
from search.forward import SOLVERS, binary, small, window, power2
from search.recipes import Recipes, compile_program

INF = 10 ** 9


def cost_of(rec: Recipes, fn):
    """Essaie fn sur une copie des recettes ; retourne (nb nouvelles valeurs, copie).

    Un plan illegal (valeur hors limites, division...) vaut INF et None.
    """
    trial = rec.copy()
    try:
        fn(trial)
    except (ValueError, AssertionError, RecursionError):
        return INF, None
    return len(trial.order) - len(rec.order), trial


def solve_neighbour(p: Puzzle, w: int = 6, k_near: int = 6) -> list:
    """Resout p en reutilisant agressivement les valeurs deja construites."""
    rec = Recipes(p)
    for t in sorted(set(p.targets)):
        if rec.has(t):
            continue

        def plan_window(rr, t=t):
            window(rr, t, w)

        best_c, best_rec = cost_of(rec, plan_window)

        # plans t = u ± r : u parmi les valeurs construites les plus proches
        pool = sorted(rec.defs, key=lambda u: abs(t - u))[:k_near]
        for u in pool:
            r = abs(t - u)
            if r == 0:
                continue
            op = "+" if t > u else "-"

            def f(rr, u=u, r=r, op=op):
                window(rr, r, w)
                rr.make(op, u, r) if op == "+" else rr.make("-", u, r)

            c, tr = cost_of(rec, f)
            if c < best_c:
                best_c, best_rec = c, tr

        # plans t = u · m ± r : u = grand radix deja construit, u*2 <= t
        big = [u for u in rec.defs if u > 1 and u * 2 <= t]
        big = sorted(big, key=lambda u: -u)[:k_near]
        for u in big:
            q, r = divmod(t, u)
            for qq, rr_, op in ((q, r, "+"), (q + 1, u * (q + 1) - t, "-")):
                if u * qq > p.limit or qq < 2:
                    continue

                def f(rr, u=u, qq=qq, rr_=rr_, op=op):
                    window(rr, qq, w)
                    x = rr.make("*", u, qq)
                    if rr_:
                        window(rr, rr_, w)
                        rr.make(op, x, rr_)

                c, tr = cost_of(rec, f)
                if c < best_c:
                    best_c, best_rec = c, tr

        if best_rec is None:                # tout a echoue : fallback scolaire
            best_rec = rec.copy()
            binary(best_rec, t)
        rec = best_rec
        assert rec.has(t)
    return compile_program(p, rec)


def _solve_neighbour_worker(job):
    """Point d'entree pour multiprocessing.Pool (doit etre au niveau module)."""
    pid, p, w, k_near = job
    try:
        return pid, solve_neighbour(p, w, k_near), None
    except (ValueError, AssertionError, RuntimeError, RecursionError) as e:
        return pid, None, f"{type(e).__name__}: {e}"


SOLVERS["neighbour"] = solve_neighbour   # integre au moteur (solver.py, benchmark)
