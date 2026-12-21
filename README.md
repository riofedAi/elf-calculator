# Elf Calculator — solveur Kaggle Santa 2026

Solveur complet pour la compétition [Kaggle Santa 2026 – The Elf Calculator](https://www.kaggle.com/competitions/santa-2026).
Objectif : pour chacun des 1 000 puzzles, produire un programme arithmétique
**le plus court possible** (somme des instructions sur tous les puzzles, plus
le total est bas, meilleur est le classement).

**État : PRODUIT FINAL FONCTIONNEL.** Pipeline complet déployé sur les
1 000 puzzles réels (`data/puzzles.csv`) : méthodes rapides → réutilisation
(neighbour) → beam search C++ → portfolio → shrink → `submission.csv` validée.

## Résultats sur la compétition réelle (1 000 puzzles)

| Étape | Score | Gain vs étape précédente |
|---|---:|---:|
| `sample_submission.csv` (fourni par Kaggle) | 1 490 379 | — |
| Portfolio Python 7 stratégies + shrink | 260 975 | ÷ 5,7 |
| + beam search width=3 (Tony Li) + shrink | 191 361 | ÷ 7,8 |
| **+ beam width=10 (konbu17) + shrink = SOUMISSION FINALE** | **172 306** | **÷ 8,6** |

Contrôle de fidélité remarquable : le beam width=10 ressort à **174 184**
instructions, le chiffre EXACT publié par konbu17 pour ce réglage — la
transcription du moteur et son intégration reproduisent l'état de l'art au
bit près. Le portfolio final (172 306) passe sous l'étape beam-portfolio du
notebook (≈173k) ; leur ≈161,5k final additionne en plus des datasets
publics de programmes (semaines de calcul Kaggle) que nous n'avons pas ici.

**Positionnement** (leaderboard consulté le 2026-12-13) : la zone or tourne
autour de 122 044 → 122 425 — notre score est au front des méthodes publiques
reproductibles mais **pas** au niveau podium en l'état ; voir `RAPPORT.md`
§4 pour l'analyse honnête et la feuille de route (fusion des datasets
publics de programmes → ~161k, puis grille beam sur 30 h CPU/semaine Kaggle).

Réglages beam = ceux du notebook officiel : `(3, α=0.18, 52/56, idx 22)` et
`(10, α=0.18, 72/88, idx 24)`. La borne triviale (1 instruction par cible
nouvelle) vaut 26 898 : aucun solveur public ne s'en approche sur des cibles
de 40-60 bits ; le notebook officiel (l'état de l'art public fourni) aboutit
à ≈161,5k (avec des datasets publics additionnels) ; notre 172 306 est obtenu avec nos seuls runs locaux.

Chaque programme de la soumission est **rejoué par le simulateur officiel**
avant d'être retenu, et le CSV fini est relu et validé intégralement
(`results/validation.csv` : 1 000/1 000 valides).

## Résultats sur l'entraînement (200 puzzles practice)

| Stratégie | Total | Moyen / puzzle | Temps |
|---|---:|---:|---:|
| `binary` (double-and-add, baseline naïve) | 254 412 | 1 272 | 2,6 s |
| `window` (Horner à fenêtres glissantes) | 61 425 | 307 | 0,7 s |
| **BEST (fusion)** | **61 419** | 307 | 3,3 s |
| lower_bound (somme) | 5 288 | 26 | — |

Par famille : `tiny` ×2,1 (quasi optimal, un puzzle au ratio 1,0),
`multiplicative` ×7,3, `shared` ×10,3, `mixed` ×12,8,
`independent` ×15,2 (la plus chère — le beam search l'attaque frontalement).

## Règles implémentées (port fidèle du juge, cf. notebook officiel)

- 48 registres `0..47` ; les valeurs de départ occupent `0..n-1`.
- Instruction `[op, i, j, d]` : `R[d] = R[i] op R[j]`, `op ∈ {+,-,*,/}`.
- Division exacte obligatoire ; toute valeur **produite** doit être dans
  `[1, value_limit]` (ni 0, ni négatif).
- Chaque instruction coûte 1, même inutile ; résultat écrase l'ancien contenu.
- `R[i]`/`R[j]` peuvent être le même registre (`R/R=1`, `R+R=2R`).
- Une cible est atteinte dès qu'elle apparaît comme **résultat** d'une
  instruction ; les cibles égales à une valeur de départ sont gratuites.
- ≤ 4 096 instructions par programme ; cellule `program` ≤ 131 072 octets.

## Architecture

```
elf_calculator/
├── calculator.py      # simulateur officiel (replay) + chargement des puzzles
├── validator.py       # validation complète d'une soumission (exit 1 si KO)
├── solver.py          # moteur principal : stratégies, validation, cache, fusion
├── benchmark.py       # tableau lower_bound vs notre score + hardest puzzles
├── optimizer.py       # shrink() + dce : post-optimisation exacte (port fidèle)
├── submission.py      # génération du CSV Kaggle (JSON compact, UTF-8)
├── solve.py           # pipeline bout-en-bout sur le fichier practice
├── final_run.py       # ORCHESTRATEUR FINAL sur les 1000 puzzles réels
│                      # (étapes solve / merge / shrink / submit, résumable)
├── search/
│   ├── recipes.py     # niveau "recettes" + compilateur registres (Belady)
│   ├── forward.py     # recherche directe : binary, window
│   ├── neighbor.py    # réutilisation (u±r, u·m±r) : méthode neighbour
│   ├── beam.cpp       # moteur beam search C++ (Tony Li via konbu17, Apache 2.0)
│   └── beam.py        # runner beam : pool de sous-processus, JSONL incrémental
├── data/              # puzzles.csv, sample_submission.csv, practice_puzzles.csv
├── solutions/         # cache {pid: programme} par stratégie + best[_shrunk].json
├── results/           # benchmark.csv, summary.json, validation.csv, beam_*.jsonl
└── tests/             # 28 tests + tests différentiels vs notebook officiel
```

Principe clé (même découpage que le notebook officiel) : une méthode ne
décide que **quoi** calculer (recettes `valeur → (op, a, b)`) ; le
compilateur `compile_program` décide **où** le stocker — émission en ordre
topologique depuis chaque cible, allocation de **Belady** (on écrase la valeur
dont la prochaine utilisation est la plus lointaine, reconstruction depuis la
recette si elle redevient utile).

**Invariant de correction** : tout programme produit est rejoué par
`calculator.replay` avant d'être retenu ; `merge_best` n'accepte qu'un
programme validé ; `shrink` ne garde un programme que si `replay` l'accepte ;
`submission.py` relit et valide le CSV fini. Aucune solution illégale ne peut
sortir du pipeline.

## Validation différentielle contre le notebook fourni

Le notebook officiel est le code de référence de la compétition ; chaque
brique a été confrontée à son original, à l'instruction près :

1. **`replay`** : copié verbatim. Les deux simulateurs rejouent toute la
   soumission : 200/200 programmes, mêmes longueurs et mêmes états finaux des
   registres, **0 divergence** (`tests/test_differential_official.py`).
2. **`binary` / `window`** : longueurs strictement identiques à
   `method_binary`/`method_window`, puzzle par puzzle (254 412 et 61 425 sur
   les 200 practice ; extrapolé ×1000 = 1 272 060 et 307 125, cohérent avec
   l'échelle publiée ≈1,24 M / ≈303 k).
3. **`neighbour` / `shrink`** : longueurs identiques à
   `method_neighbour`/`shrink` verbatim sur 8 puzzles practice
   (2 156 = 2 156 avant et après shrink) — script
   `scripts/nb_neighbour_shrink_compare.py`.
4. **`beam.cpp`** : transcrit verbatim (cell 20), compilé `-std=c++17 -O3
   -march=native` ; chaque sortie est de toute façon rejouée avant d'être
   retenue. Score sample recalculé = 1 490 379, exactement la valeur publiée.

## Utilisation

```bash
# ---- produit final (1000 puzzles réels) ----
g++ -std=c++17 -O3 -march=native search/beam.cpp -o search/beam   # une fois
python final_run.py all          # solve → merge → shrink → submission.csv
python final_run.py merge --beams results/beam_w3.jsonl results/beam_w10.jsonl
python final_run.py shrink && python final_run.py submit   # après un nouveau beam

# ---- entraînement / analyse ----
python solve.py                  # pipeline bout-en-bout sur practice
python benchmark.py              # benchmark vs lower_bound
python validator.py --submission submission.csv --puzzles data/puzzles.csv

# ---- tests ----
python tests/test_calculator.py && python tests/test_solver.py
python tests/test_differential_official.py   # équivalence vs notebook officiel
```

Tout est **déterministe** (mêmes entrées → mêmes programmes, vérifié par
test). Le beam tourne en arrière-plan avec sortie JSONL **incrémentale** :
un run interrompu reprend où il s'était arrêté, et les résultats partiels
sont utilisables par le portfolio dès qu'ils existent.

## Recette du score (ce qui a payé, dans l'ordre)

1. **`window`** : ×2^s en 1 instruction → 61 425 vs 254 412 sur practice (÷4).
2. **Beam search** (recherche inverse `child·factor ± atom` sur dictionnaire
   de feuilles) : 191 867 sur les 1000 réels vs 260 975 pour le portfolio
   Python complet (÷1.4), le gros gain sur la famille `independent`.
3. **Portfolio `merge`** : garder le plus court programme valide par puzzle
   parmi beam w3, beam w10, 7 stratégies Python et le sample — ne peut
   jamais dégrader.
4. **`shrink`** : réécriture exacte instruction par instruction + dead-code
   elimination — gain garanti (−454 sur le portfolio beam, −3 211 sur le
   portfolio Python).
5. **w-sweep + k_near** : window w∈{4..7} et neighbour k_near∈{6,12} en
   membres séparés du portfolio : quelques dizaines de puzzles gagnés au
   merge pour le coût de quelques minutes de calcul.

## Limites connues

- Le compilateur Python n'écrase jamais les registres de départ (jamais un
  problème ici : ≤ 8 départs) ; le moteur C++ a sa propre allocation, plus
  permissive.
- Avec 2 cœurs, le beam width=10 demande ~20 min pour les 1 000 puzzles ;
  sur une session Kaggle (4+ cœurs) c'est proportionnellement plus rapide, et
  d'autres réglages (`width` 1→100, `alpha` 0.10→0.35) peuvent être ajoutés
  au portfolio — chaque run ne peut que baisser le score.
