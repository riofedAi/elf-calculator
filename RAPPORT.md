# Rapport final — Santa 2026 : The Elf Calculator

**Date : 2026-12-13 · Auteur : agent ZCode (glm) · Statut : produit final livré et validé**

Ce rapport répond à trois questions : **que demande la compétition**, **quel
résultat a été obtenu et comment**, et **ce résultat est-il de niveau
victoire ?** (réponse honnête et chiffrée, sources en section 4).

---

## 1. Objectif de la compétition (ce qui est attendu)

Compétition d'optimisation Kaggle « Santa 2026 — The Elf Calculator » :
<https://www.kaggle.com/competitions/santa-2026>.

- Chacun des **1 000 puzzles** fournit : quelques **valeurs de départ**
  (≤ 8 petits nombres, ~10 bits) et jusqu'à **32 cibles** (géants de 40-60
  bits, jusqu'à ~10¹⁸), plus une borne `value_limit` et 48 registres.
- On écrit pour chaque puzzle un **programme arithmétique** : une liste
  d'instructions `[op, i, j, d]` signifiant `R[d] = R[i] op R[j]`,
  `op ∈ {+ − × ÷}`.
- **Règles du juge** (portées fidèlement dans `calculator.replay`, vérifié à
  l'instruction près contre le notebook officiel) :
  - toute valeur **produite** doit être un entier **strictement positif et
    ≤ `value_limit`** ; la division doit être **exacte** (pas de reste) ;
  - les registres de départ ne contiennent que les valeurs de départ, les
    autres sont vides ; lire un registre vide est illégal ;
  - une **cible est atteinte** dès qu'elle apparaît comme **résultat** d'une
    instruction (les cibles égales à une valeur de départ sont gratuites) ;
  - ≤ **4 096 instructions** par programme ; cellule CSV `program`
    ≤ **131 072 octets** (UTF-8) ; une seule instruction illégale rejette le
    puzzle entier.
- **Score = somme des longueurs des 1 000 programmes. Plus c'est bas,
  mieux c'est.** Pas de découpage public/privé : le score calculé localement
  est le score du classement.
- Repères : borne triviale **26 898** (1 instruction par cible nouvelle,
  inatteignable en pratique) ; `sample_submission.csv` fourni par Kaggle :
  **1 490 379**.

## 2. Résultat obtenu (exact et vérifié)

**Soumission finale : 172 306 instructions** — 1 000/1 000 programmes
valides, validés par relecture complète (`validator.py`, exit 0 ;
`results/validation.csv`). Le fichier à soumettre sur Kaggle est
`submission.csv`.

| Étape du pipeline | Score (1 000 puzzles réels) | Gain cumulé |
|---|---:|---:|
| `sample_submission.csv` (fourni) | 1 490 379 | — |
| Portfolio Python 7 stratégies + shrink | 260 975 | ÷ 5,7 |
| + beam search width=3 + shrink | 191 361 | ÷ 7,8 |
| **+ beam width=10 + shrink = FINALE** | **172 306** | **÷ 8,6** |

**Preuves de fidélité (la valeur est exacte, pas estimée) :**

1. `replay` copié **verbatim** du notebook officiel ; les deux simulateurs
   rejouent les programmes avec mêmes longueurs et mêmes états finaux de
   registres (**0 divergence**, `tests/test_differential_official.py`).
2. `binary`, `window`, `neighbour`, `shrink` : longueurs **identiques à
   l'instruction près** aux fonctions originales du notebook, puzzle par
   puzzle.
3. `beam.cpp` transcrit verbatim (moteur de Tony Li via konbu17, Apache 2.0) :
   le réglage width=10 ressort à **174 184 instructions — le chiffre EXACT
   publié** par konbu17 pour ce réglage. Le score du sample recalculé
   (**1 490 379**) est également exact au bit près.
4. Chaque programme retenu (chaque source, chaque fusion, chaque shrink) a
   été **rejoué par le simulateur avant d'être accepté** : aucune solution
   illégale ne peut sortir du pipeline.

Artefacts du résultat : `submission.csv` (à soumettre),
`solutions/best_shrunk.json` (les programmes retenus),
`results/validation.csv` (rapport de validation puzzle par puzzle),
`results/beam_w3.jsonl` / `results/beam_w10.jsonl` (sorties beam validées).

## 3. Procédure complète (comment on l'a obtenu)

Environnement : sandbox Linux **2 cœurs CPU / 3 Go RAM** (aucun GPU utile :
le problème est arithmétique et CPU), g++ 14.2.

1. **Fidélité d'abord.** Lecture intégrale du notebook officiel fourni (le
   code de référence de la compétition) ; transcription de `replay` verbatim ;
   **tests différentiels** simulateur vs juge sur toute la soumission, puis
   méthodes vs méthodes (parité à l'instruction près). Sans cette base, aucun
   score n'aurait de valeur : une seule instruction illégale annule le puzzle.
2. **Méthodes rapides (Python, parallèle 2 cœurs).**
   - `binary` : double-and-add scolaire (baseline, 254 412 sur les 200
     puzzles practice) ;
   - `window` : Horner à fenêtres glissantes — multiplier par 2^s déjà
     construit coûte 1 instruction ; essais w ∈ {4, 5, 6, 7} comme membres
     séparés du portfolio ;
   - `neighbour` (méthode « reuse » du notebook) : chaque cible est
     construite de toutes pièces OU comme `u ± r` (u déjà construit, proche)
     OU comme `u·m ± r` (grand radix déjà construit) ; `cost_of()` essaie
     chaque plan sur une **copie** des recettes et garde le moins cher ;
     essais k_near ∈ {6, 12}.
   - Compilateur registres commun : émission en ordre topologique +
     allocation de **Belady** (écraser la valeur dont la prochaine
     utilisation est la plus lointaine, reconstruire depuis la recette si
     elle redevient utile).
3. **Beam search C++ (le gros gain).** Moteur de Tony Li/konbu17 transcrit
   verbatim (`search/beam.cpp`), compilé `g++ -std=c++17 -O3 -march=native`.
   Recherche **inverse** : depuis la cible T, on la « pèle » en
   `T = enfant·facteur ± atome` avec facteur/atome tirés d'un dictionnaire
   d'expressions (feuilles + tout ce qui est atteignable en ≤ 2
   instructions), beam classé par `instructions + α·log2(restant)`.
   Runner (`search/beam.py`) : un sous-processus par puzzle, pool de 2
   workers, **JSONL incrémental** (chaque résultat validé par `replay` puis
   écrit immédiatement) → run interruptible/reprise, résultats partiels
   utilisables. Deux réglages du notebook : `(3, 0.18, 52/56, idx 22)` →
   **191 867** en 437 s ; `(10, 0.18, 72/88, idx 24)` → **174 184** en
   1 812 s ; **0 échec sur 2 000 résolutions**.
4. **Portfolio.** `merge_best` conserve, par puzzle, le programme **validé**
   le plus court parmi toutes les sources : 2 beams + 7 caches Python +
   `sample_submission.csv` (filet de sécurité) → 172 680.
5. **Shrink + dead-code elimination** (port fidèle du notebook) : réécriture
   exacte instruction par instruction — remplacer une instruction par une
   autre opération à un opérande près produisant la **même** valeur, ne
   garder le changement que si le dce raccourcit ; −374 instructions →
   **172 306**.
6. **Validation finale** : relecture complète du CSV (entête, JSON, tailles
   de cellules, replay des 1 000 programmes) — **exit 0**, 1000/1000.
7. **Régression permanente** : 28 tests unitaires + tests différentiels vs
   notebook, tous verts à la livraison.

Chronologie réelle : ~35 min de calcul total (beams en arrière-plan,
méthodes Python en parallèle), le reste étant le code et les tests.

## 4. Ce score est-il de niveau victoire ? (réponse honnête)

**Réponse courte : non, pas pour gagner — oui pour le front des méthodes
publiques reproductibles.** Les chiffres :

- **Classement réel (consulté le 2026-12-13, extraits du leaderboard
  Kaggle)** : la zone or tourne autour de **122 044 → 122 425** (rangs 1-4 :
  Grinch's Ultimatum 122 044, Victor Mercklé 122 049, wata 122 179, Smart
  Santa 122 425) ; une discussion du 2026-12-08 parle d'une « frontière » à
  ~125 k vers des top scores à ~122,6 k. Source :
  <https://www.kaggle.com/competitions/santa-2026/leaderboard>.
- **Notre 172 306** se situe ~50 000 instructions **au-dessus** de la zone
  de médailles. C'est le niveau du **meilleur stade public reproductible** :
  il bat l'étape beam-portfolio du notebook officiel (≈173 k) et reproduit
  exactement le réglage le plus fort publié (174 184). Le notebook officiel
  atteint ≈161,5 k seulement en **fusionnant des datasets publics de
  programmes** (konbu17, thisray) — des semaines de calcul communautaire
  pré-embarqué, que nous n'avons pas ici. Un concurrent sur Reddit bloqué à
  124 546 indique pareillement que ses derniers gains venaient de la fusion
  de ces datasets.

**Ce qu'on peut affirmer sans exagérer :**

1. Le score est **exact et vérifié** (1000/1000 valides, parité bit à bit
   avec les références publiées) — pas une estimation ;
2. C'est **le meilleur résultat reproductible from scratch en ~35 min sur
   2 cœurs** avec les méthodes publiées, et il améliore d'environ 1 900
   instructions le stade équivalent du notebook de référence ;
3. **Ce n'est pas un score de podium en l'état** : l'écart avec le top
   (~122 k) se comble par (a) la fusion des datasets publics de programmes,
   (b) des semaines de runs beam en portfolio (30 h CPU/semaine gratuites
   sur Kaggle, 4 notebooks en parallèle), (c) les améliorations listées par
   le notebook comme ouvertes (recherche register-aware, « cheapest target
   first », meet-in-the-middle exact pour les petits puzzles).

**Feuille de route pour viser le podium depuis ce projet** (par gain
attendu) :

1. Ajouter les datasets publics de programmes en sources de `merge_best`
   (ils existent : konbu17 « santa-2026-elf-calculator-programs », thisray
   « santa-2026-two-step-dictionary-submission ») — saut immédiat vers
   ~161 k ;
2. Porter le portfolio sur Kaggle (30 h CPU/semaine, 4 notebooks) et lancer
   une grille de réglages beam (width 1→100, α 0.10→0.35, feuilles 40→96,
   ordres de cibles mélangés) — chaque run ne peut qu'améliorer ;
3. Implémenter la recherche **register-aware** (facturer le coût réel de
   reconstruction dans le classement du beam) ;
4. MITM exact pour les puzzles courts ; extensions de `shrink` (remplacer
   2 instructions par 1, ré-router des sous-chaînes).

## 5. Comment reproduire (tout est déterministe)

```bash
cd elf_calculator
g++ -std=c++17 -O3 -march=native search/beam.cpp -o search/beam   # une fois
python final_run.py all            # solve → merge → shrink → submission.csv
python final_run.py merge --beams results/beam_w3.jsonl results/beam_w10.jsonl
python final_run.py shrink && python final_run.py submit
python validator.py --submission submission.csv --puzzles data/puzzles.csv
python tests/test_calculator.py && python tests/test_solver.py
python tests/test_differential_official.py     # équivalence vs notebook officiel
```

Le beam est résumable (JSONL incrémental) ; les caches `solutions/` rendent
chaque étape idempotente. Sur 2 cœurs : beams ≈ 437 s (w3) + 1 812 s (w10),
méthodes Python ≈ 5 min, shrink ≈ 20 s.

## 6. Contenu de ce paquet

| Élément | Rôle |
|---|---|
| `RAPPORT.md` | ce rapport (objectif, résultat, procédure, positionnement) |
| `README.md` | architecture du projet, règles, utilisation détaillée |
| `submission.csv` | **la soumission Kaggle** (172 306, validée) |
| `*.py` (racine) | simulateur, validateur, solveur, optimiseur, orchestrateur |
| `search/` | recettes+compilateur, méthodes, beam.cpp (C++) + runner |
| `tests/` | 28 tests + tests différentiels vs notebook officiel |
| `data/puzzles.csv`, `data/practice_puzzles.csv` | les données (le `sample_submission.csv`, 20 Mo, se télécharge sur Kaggle) |
| `solutions/best.json`, `solutions/best_shrunk.json` | les programmes retenus (avant/après shrink) |
| `results/` | beams validés (JSONL), validation.csv, benchmark, logs |
