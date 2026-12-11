# Optimisation de l'agrégation des mesures QS

L'agrégation d'une année de mesures QS passe de 5,5 s à 1,65 s, avec des CSV de sortie strictement identiques.
Branche `perf/optimise-aggregation-qs`, commit `e193b0e`.

## Contexte

L'étape concernée est `aggregate_mesure_qs` (`offre_realisee/domain/usecases/aggregate_mesure_qs.py`). Elle relit
les CSV de mesures journalières produits par l'étape mesure, les regroupe par période et somme les compteurs par
ligne. `compute_qs` la lance pour 2 niveaux (`by_period`, `by_period_weekdays`) et 2 types de mesure (ponctualité,
régularité). Sur une année, ce calcul était lent.

## Diagnostic

Deux postes expliquent 90 % du temps : la relecture des CSV journaliers et le parsing répété du calendrier
scolaire. Profilage `cProfile` d'un run de 8,4 s sur une année synthétique :

| Poste                                                | Part du temps | Cause                                                                                                       |
|:-----------------------------------------------------|:--------------|:------------------------------------------------------------------------------------------------------------|
| Lecture des CSV journaliers (`get_daily_mesure_qs`)  | ~70 %         | Chaque fichier est relu une fois par niveau d'agrégation : 1460 lectures pour 730 fichiers                  |
| Calcul de la période (`get_period_name`)             | ~20 %         | À chaque date, le calendrier est refiltré (`str.startswith`) et ses dates reparsées (`pd.to_datetime`)      |
| Agrégation et écriture                               | ~10 %         | `groupby` + `sum` par période, écriture des CSV agrégés                                                     |

## Changements apportés

1. **Lecture unique des mesures journalières.** `aggregate_mesure_qs` accepte un niveau d'agrégation ou une liste.
   Il calcule les dates de tous les niveaux, lit chaque jour une seule fois, puis agrège chaque période depuis ce
   cache en mémoire.
2. **Lecture parallèle.** Les CSV sont lus via un `ThreadPoolExecutor` de `n_thread` threads : la lecture est
   dominée par les entrées/sorties, des threads suffisent. `compute_qs` transmet `--n-thread`.
3. **Calendrier scolaire parsé une fois.** `generate_suffix_by_aggregation` extrait les intervalles de vacances au
   premier besoin (`lru_cache`), puis chaque date ne fait qu'un test d'intervalle. L'extraction reste paresseuse :
   les niveaux sans période (`by_month`, `by_year`…) ne touchent pas au calendrier.
4. **Refacto.** `aggregate_df` passe dans `domain/entities/aggregation/aggregate_df.py` (logique pure, sans I/O).
   Les valeurs par défaut mutables (`read_options={}`) deviennent `None`. Le cas sans données utilise
   `column_order_agregated`, sans `if/elif` par type de mesure.

Le test unitaire de `aggregate_df` est déplacé dans `tests/test_unit/domain/entities/aggregation/test_aggregate_df.py`.

## Résultats et non-régression

Le temps d'agrégation d'une année est divisé par 2,1 sans parallélisme et par 3,3 avec 6 threads.

| Version                 | Temps total (s) | Gain  |
|:------------------------|:----------------|:------|
| Avant (`cce168a`)       | 5,49            | —     |
| Après, `n_thread=1`     | 2,60            | × 2,1 |
| Après, `n_thread=6`     | 1,65            | × 3,3 |

Données : 365 jours × 1500 lignes, ponctualité et régularité (730 CSV journaliers), les 2 niveaux lancés par
`compute_qs` (24 CSV agrégés). Données synthétiques : pas encore de mesure sur le volume réel.

Non-régression :

- les 24 CSV agrégés sont identiques octet par octet à ceux de l'ancienne version (`diff -r`) ;
- les 93 tests de la suite passent ;
- `flake8 offre_realisee` ne signale rien.

## Compatibilité

Les appels existants à `aggregate_mesure_qs` fonctionnent sans modification.

| Élément                         | Avant                                 | Après                                         |
|:--------------------------------|:--------------------------------------|:----------------------------------------------|
| `aggregation_level`             | un `AggregationLevel`                 | un `AggregationLevel` ou une liste            |
| `n_thread`                      | absent                                | `int`, 1 par défaut                           |
| `read_options`, `write_options` | `dict = {}`                           | `Optional[dict] = None`                       |
| `aggregate_df`                  | `domain.usecases.aggregate_mesure_qs` | `domain.entities.aggregation.aggregate_df`    |
| `get_period_name`               | inchangée                             | inchangée                                     |

Les mesures journalières de la plage restent en mémoire le temps de l'agrégation (environ 365 petits DataFrames par
type de mesure pour un an). Le format des fichiers d'entrée et de sortie ne change pas.

## Pistes suivantes

Avec 1 thread, le temps restant vient presque entièrement de la lecture des CSV.

- Mesurer sur le volume réel d'une année, en lançant séparément `--no-mesure` et `--no-aggregation`, pour savoir si
  la lenteur ressentie vient de l'étape mesure (`create_mesure_qs_*`) plutôt que de l'agrégation.
- Écrire les mesures journalières en parquet (ou dans un seul fichier partitionné) plutôt qu'en CSV. Cela change le
  format attendu entre l'étape mesure et l'étape agrégation : à décider avant de le faire.
- Traiter la division par zéro de `aggregate_df` quand `NOMBRE_PASSAGES_THEORIQUES` vaut 0 (taux en `inf` ou `NaN`).
  C'est un changement de résultat, pas de performance.

## Reproduire le benchmark

1. Générer une année synthétique (365 jours × 1500 lignes par type de mesure) dans un dossier `data/` : un
   `input/calendrier_scolaire.parquet` (celui de `tests/test_data/input/` convient) et un CSV par jour dans
   `output/<mesure_type>/mesure_<mesure_type>_<YYYY_MM_DD>.csv`, avec les colonnes de `Mesure.column_order`.
2. Chronométrer l'ancienne version : un appel à `aggregate_mesure_qs` par niveau et par type de mesure.
3. Chronométrer la nouvelle : un appel par type de mesure avec
   `aggregation_level=[AggregationLevel.by_period, AggregationLevel.by_period_weekdays]` et `n_thread` = 1 puis 6.
4. Comparer les sorties avec `diff -r` sur `output/by_period` et `output/by_period_weekdays`.
