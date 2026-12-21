# Optimisation du calcul des mesures QS

## Problème et décision

- **Cause** : les mesures étaient calculées arrêt par arrêt avec pandas (DataFrames créés, triés, concaténés des milliers
  de fois par jour).
- **Décision 1** : calcul par arrêt en NumPy, un seul DataFrame pour tous les arrêts. Règles de calcul et algorithme
  d'assignation (`linear_sum_assignment`) inchangés.
- **Décision 2** : avec un seul jour (ou moins de jours que de processus), `--n-thread` ne servait à rien. Le travail
  est désormais réparti par lots de lignes de transport (voir plus bas).

## Résultats

Données synthétiques, 8 cœurs partagés. Pipeline complet (mesure + agrégation), ancien code = commit `cc169c3`.

| Cas                              | Ancien | Nouveau, 1 processus | 4 processus | 8 processus |
|:---------------------------------|-------:|---------------------:|------------:|------------:|
| 7 jours, 1,0 M de lignes¹        |  101 s |       15,3 s (× 6,6) |  5,3 s (×19)|  7,5 s (×13)|
| 1 jour, 1,0 M de lignes²         |  285 s |       16,2 s (× 17,6)| 6,5 s (×44) |  5,4 s (×53)|

Mesure seule, 1 jour de 2,8 M de lignes² : **2 622 s → 38,6 s (× 68)** à 1 processus, **12 s** à 8 processus
(11,6 à 12,8 s).

Mois de 31 jours (86,4 M de lignes², mesure seule) :

| Processus | Nouveau                | Ancien (estimé)         | Gain   |
|----------:|:-----------------------|:------------------------|-------:|
|         1 | ~20 min (estimé)       | ~22 h 35                |   × 68 |
|         4 | **9 min 28 s**         | ~5 h 39                 |   × 36 |
|         8 | **8 min 21 s**         | ~2 h 49                 |   × 20 |

Estimations : 31 × temps d'un jour (38,6 s nouveau ; 2 622 s ancien), divisé par le nombre de processus pour l'ancien
(parallélisme parfait supposé, donc favorable à l'ancien). Le nouveau code ne gagne que × 2,1 (4 processus) et × 2,4
(8 processus) sur 1 processus : la mesure est probablement limitée par la lecture des fichiers et la mémoire (non
vérifié).

¹ 70 lignes de transport, 6 arrêts par course. ² 490 à 500 lignes de transport (le gain dépend du profil des données,
voir « Complexité »), 6 arrêts par course ; 25 pour le grand jour et le mois.

## Complexité

Calcul seul, 1 jour, 1 processus, médiane de 3, volume doublé à chaque palier (50 k à 400 k de lignes de données).
Axe A : plus de lignes de transport, passages par arrêt constants. Axe B : 20 lignes de transport, plus de passages
par arrêt.

| Cas                   |   50 k |  100 k |  200 k |   400 k | Croissance du temps (volume ×2) |
|:----------------------|-------:|-------:|-------:|--------:|:--------------------------------|
| A ponctualité, nouveau|  0,48 s|  0,98 s|  1,93 s|  3,54 s | ×2 : linéaire                   |
| A ponctualité, ancien |  2,0 s |  4,9 s | 12,9 s | 41 s    | ×2,5 à ×3,2 : superlinéaire     |
| A régularité, nouveau |  0,17 s|  0,36 s|  0,71 s|  1,34 s | ×2 : linéaire                   |
| A régularité, ancien  |  2,3 s |  4,6 s |  9,5 s | 21,9 s  | ×2 à ×2,3                       |
| B ponctualité, nouveau|  0,60 s|  1,91 s|  8,3 s | **34,8 s** | ×3 à ×4 : **quadratique**    |
| B ponctualité, ancien |  2,05 s|  3,8 s | 11 s   | 38,8 s  | ×1,9 à ×3,5                     |
| B régularité, nouveau |  0,17 s|  0,26 s|  0,49 s|  0,92 s | ×1,5 à ×1,9                     |
| B régularité, ancien  |  1,9 s |  2,6 s |  3,7 s |  5,6 s  | ×1,4 à ×1,5                     |

- Le nouveau code est linéaire quand le volume vient de plus de lignes de transport (axe A), dans les deux mesures.
- Le nouveau code reste quadratique en ponctualité quand les passages par arrêt augmentent (axe B) : à 400 k de lignes
  de données, il n'est pas plus rapide que l'ancien (34,8 s contre 38,8 s). Cause probable : l'assignation
  (`linear_sum_assignment`) par arrêt, conservée ; non isolée par un profilage.
- Le gain annoncé plus haut dépend donc du profil : élevé avec beaucoup de lignes de transport et peu de passages par
  arrêt, à vérifier sur données réelles.
- L'ancien code n'était pas quadratique en régularité vis-à-vis des passages par arrêt.
- Ces essais ne couvrent ni la lecture, ni l'écriture, ni l'agrégation.

## Dilemme : comment répartir le travail entre processus

Temps du calcul seul (sans lecture des fichiers), 8 processus sauf mention, médiane de 3, en secondes, environ 1 M de
lignes de données. Tous les résultats sont identiques à ceux du calcul à 1 processus.

| Découpage                               | 7 jours, ponctualité | 7 jours, régularité | 1 jour, ponctualité | 1 jour, régularité |
|:----------------------------------------|---------------------:|--------------------:|--------------------:|-------------------:|
| 1 processus (référence)                 |                 9,01 |                3,41 |               12,40 |               3,59 |
| Par jour                                |             **2,32** |            **0,88** |               11,72 |               3,63 |
| Par ligne de transport (jour × ligne)   |                 4,72 |                2,96 |                9,48 |               6,91 |
| Par lots de lignes, 4 lots              |                 2,74 |                0,96 |                4,43 |               1,23 |
| Par lots de lignes, **8 lots**          |                 2,84 |                1,12 |            **3,70** |           **0,99** |
| Par lots de lignes, 16 lots             |                 3,22 |                1,45 |                3,91 |               1,15 |
| Par groupes de 50 arrêts (ponctualité)  |                 7,00 |                   — |                6,41 |                  — |
| Par groupes de 200 arrêts (ponctualité) |                 8,31 |                   — |                5,93 |                  — |
| Par groupes de 800 arrêts (ponctualité) |                12,54 |                   — |                6,96 |                  — |

Décisions :

- **Par jour** : le meilleur dès qu'il y a assez de jours, sans effet sur 1 jour.
- **Par ligne de transport** : trop fin (coût fixe par tâche), plus lent que 1 processus en régularité sur 1 jour.
- **Par arrêts** : écarté. Seul le calcul propre à chaque arrêt se parallélise, le reste (scores par ligne, assemblage)
  reste sur un processus, et le retour des résultats coûte cher. Et certaines règles croisent plusieurs arrêts d'une
  même ligne (une seule situation inacceptable par course) : on ne peut pas tout calculer arrêt par arrêt.
- **Par lots de lignes** : retenu. Une ligne n'est jamais coupée, donc le résultat est exact ; nombre de lots = nombre
  de processus (8 lots : meilleur sur 1 jour).

Règle appliquée (`offre_realisee/domain/usecases/calcul_en_parallele.py`, commune aux deux mesures) : si le nombre de
jours est supérieur ou égal au nombre de processus, un processus par jour ; sinon les jours sont traités un par un et
leurs lignes de transport réparties en lots équilibrés (en nombre de lignes de données).

Décision annexe : les données du jour sont transmises aux processus à leur création (héritage sans copie)
plutôt qu'envoyées lot par lot. La sérialisation coûtait environ 1,3 s par million de lignes, ce qui annulait le gain
de la régularité.

## Tests et non-régression

- 104 tests passent ; `flake8 offre_realisee` ne signale rien.
- Sorties CSV comparées à l'ancien code (octet par octet) : identiques à 1 et 8 processus sur 7 jours (26 fichiers),
  à 1, 4 et 8 processus sur 1 jour de 1 M de lignes ; identiques à 1 processus sur le grand jour. Smoke test du pipeline complet,
  ancien contre nouveau : 14 fichiers identiques.
- Tests ajoutés : répartition en lots, équivalence avec le calcul en bloc, ordre stable, cas vides, règle jours/lots
  (cas limite jours = processus), passage de `--n-thread` dans les deux mesures. Des mutations injectées (tri retiré,
  lots vides gardés, `>=` changé en `>`, filtre par lot retiré, `n_thread` ignoré) sont toutes détectées.
- Revue indépendante par 3 sous-agents : validation jusqu'à 16 processus, trois méthodes de création des processus.
  Elle a fait corriger trois défauts : `KeyError` quand tous les lots sont vides, erreur sur entrée vide, ordre des
  lignes modifié par un tri non stable.

**Régression trouvée par la campagne de mesure** : sur le grand jour, 8 processus donnaient 1 compteur différent de 1
(1 ligne de transport sur 500, 1 passage de plus sans horaire réel attribué). Cause : `drop_duplicates_heure_theorique`
triait par heure réelle avec un tri non stable, dont l'ordre des ex æquo dépend de la taille des données, donc des
lots. Correctif : tri stable. Test ajouté (échoue sans le correctif). Après correctif, 1 et 8 processus donnent des CSV
identiques, et le résultat à 1 processus est inchangé.

## Limites

- Un peu moins de jours que de processus (7 jours, 8 processus) : la règle choisit les lots alors que le découpage par
  jour est plus rapide (pipeline complet : 7,5 s contre 5,3 s à 4 processus ; calcul seul : 2,84 s contre 2,32 s).
- Un lot ne peut pas être plus petit que la plus grosse ligne de transport.
- Mémoire non mesurée en mode lots (les données peuvent être copiées dans chaque processus selon la méthode de création).
- Mesures faites sur une machine partagée : les temps varient d'une session à l'autre ; les gains sont des rapports
  mesurés dans une même session.
- Les anciens chiffres de gain par optimisation (version précédente de ce document) ont été retirés : les versions
  intermédiaires n'existent plus, ils ne sont pas reproductibles.

**Reste à faire :** comparer les sorties, et les temps, sur des données réelles.
