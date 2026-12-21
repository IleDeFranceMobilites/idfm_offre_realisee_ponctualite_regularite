# Optimisation du calcul des mesures QS

## Problème et décision

- **Cause** : les mesures étaient calculées arrêt par arrêt avec pandas (DataFrames créés, triés, concaténés des milliers
  de fois par jour).
- **Décision 1** : calcul par arrêt en NumPy, un seul DataFrame pour tous les arrêts. Règles de calcul et algorithme
  d'assignation (`linear_sum_assignment`) inchangés.
- **Décision 2** : avec un seul jour (ou moins de jours que de processus), `--n-thread` ne servait à rien. Le travail
  est désormais réparti par lots de lignes de transport (voir plus bas).
- **Décision 3** : score de ponctualité (`compliance_score.py`) compilé avec numba (une seule passe sur la matrice au
  lieu d'une douzaine), et agrégation par ligne en pandas vectorisé (colonnes booléennes puis un seul `groupby.sum()`
  au lieu de lambdas Python).

## Résultats

Données synthétiques, 8 cœurs partagés. Pipeline complet (mesure + agrégation), ancien code = commit `cc169c3`.

| Cas                              | Ancien | Nouveau, 1 processus | 4 processus | 8 processus |
|:---------------------------------|-------:|---------------------:|------------:|------------:|
| 7 jours, 1,0 M de lignes¹        |  107 s |        9,3 s (× 11,5)| 3,4 s (×31) | 6,3 s (×17) |
| 1 jour, 1,0 M de lignes²         |  293 s |       10,1 s (× 29)  | 4,1 s (×72) | 4,0 s (×73) |

Mesure seule, 1 jour de 2,8 M de lignes² : **2 622 s → 26,8 s (× 98)** à 1 processus, **8,9 s** à 8 processus
(ancien non remesuré dans cette session ; 39,8 s avant numba et agrégation pandas).

Mois de 31 jours (86,4 M de lignes², mesure seule) :

| Processus | Nouveau                | Ancien (estimé)         | Gain   |
|----------:|:-----------------------|:------------------------|-------:|
|         1 | ~14 min (estimé)       | ~22 h 35                |   × 98 |
|         4 | **6 min 4 s**          | ~5 h 39                 |   × 56 |
|         8 | **6 min 18 s**         | ~2 h 49                 |   × 27 |

Estimations : 31 × temps d'un jour (26,8 s nouveau ; 2 622 s ancien), divisé par le nombre de processus pour l'ancien
(parallélisme parfait supposé, donc favorable à l'ancien). Le nouveau code ne gagne que × 2,3 (4 processus) et × 2,2
(8 processus) sur 1 processus, et 8 processus ne vont pas plus vite que 4 : la mesure est probablement limitée par la
lecture des fichiers et la mémoire (non vérifié ; 8 processus occupent 1,5 à 2 Go chacun).

¹ 70 lignes de transport, 6 arrêts par course. ² 490 à 500 lignes de transport (le gain dépend du profil des données,
voir « Complexité »), 6 arrêts par course ; 25 pour le grand jour et le mois.

## Complexité

Calcul seul, 1 jour, 1 processus, médiane de 3 (nouveau code remesuré, ancien code mesuré avant numba), volume doublé à chaque palier (50 k à 400 k de lignes de données).
Axe A : plus de lignes de transport, passages par arrêt constants. Axe B : 20 lignes de transport, plus de passages
par arrêt.

| Cas                   |   50 k |  100 k |  200 k |   400 k | Croissance du temps (volume ×2) |
|:----------------------|-------:|-------:|-------:|--------:|:--------------------------------|
| A ponctualité, nouveau|  0,20 s|  0,49 s|  0,80 s|  1,60 s | ×1,6 à ×2,5 : ≈ linéaire        |
| A ponctualité, ancien |  2,0 s |  4,9 s | 12,9 s | 41 s    | ×2,5 à ×3,2 : superlinéaire     |
| A régularité, nouveau |  0,18 s|  0,36 s|  0,66 s|  1,34 s | ×1,8 à ×2 : linéaire            |
| A régularité, ancien  |  2,3 s |  4,6 s |  9,5 s | 21,9 s  | ×2 à ×2,3                       |
| B ponctualité, nouveau|  0,31 s|  0,90 s|  3,4 s | **15,6 s** | ×2,9 à ×4,7 : **quadratique** |
| B ponctualité, ancien |  2,05 s|  3,8 s | 11 s   | 38,8 s  | ×1,9 à ×3,5                     |
| B régularité, nouveau |  0,18 s|  0,28 s|  0,47 s|  0,95 s | ×1,6 à ×2                      |
| B régularité, ancien  |  1,9 s |  2,6 s |  3,7 s |  5,6 s  | ×1,4 à ×1,5                     |

- Le nouveau code est linéaire quand le volume vient de plus de lignes de transport (axe A), dans les deux mesures.
- Le nouveau code reste quadratique en ponctualité quand les passages par arrêt augmentent (axe B) : à 400 k de lignes
  de données, il met 15,6 s contre 38,8 s pour l'ancien, soit un gain de × 2,5 seulement. Cause probable : l'assignation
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
| 1 processus (référence)                 |                 3,86 |                3,56 |                5,48 |               3,94 |
| Par jour                                |             **1,10** |            **1,01** |                5,37 |               3,73 |
| Par ligne de transport (jour × ligne)   |                 3,26 |                3,37 |                8,96 |               7,34 |
| Par lots de lignes, 4 lots              |                 1,20 |                1,18 |                2,44 |               1,33 |
| Par lots de lignes, **8 lots**          |                 1,33 |                1,35 |                2,48 |           **1,21** |
| Par lots de lignes, 16 lots             |                 1,69 |                1,86 |            **2,26** |               1,22 |
| Par groupes de 50 arrêts (ponctualité)  |                 4,96 |                   — |                4,32 |                  — |
| Par groupes de 200 arrêts (ponctualité) |                 5,15 |                   — |                4,34 |                  — |
| Par groupes de 800 arrêts (ponctualité) |                 7,41 |                   — |                4,40 |                  — |

Décisions :

- **Par jour** : le meilleur dès qu'il y a assez de jours, sans effet sur 1 jour.
- **Par ligne de transport** : trop fin (coût fixe par tâche), plus lent que 1 processus en régularité sur 1 jour.
- **Par arrêts** : écarté. Seul le calcul propre à chaque arrêt se parallélise, le reste (scores par ligne, assemblage)
  reste sur un processus, et le retour des résultats coûte cher. Et certaines règles croisent plusieurs arrêts d'une
  même ligne (une seule situation inacceptable par course) : on ne peut pas tout calculer arrêt par arrêt.
- **Par lots de lignes** : retenu. Une ligne n'est jamais coupée, donc le résultat est exact ; nombre de lots = nombre
  de processus (8 lots : équivalent à 16 sur 1 jour, plus rapide que 16 sur 7 jours).

Règle appliquée (`offre_realisee/domain/usecases/calcul_en_parallele.py`, commune aux deux mesures) : si le nombre de
jours est supérieur ou égal au nombre de processus, un processus par jour ; sinon les jours sont traités un par un et
leurs lignes de transport réparties en lots équilibrés (en nombre de lignes de données).

Décision annexe : les données du jour sont transmises aux processus à leur création (héritage sans copie)
plutôt qu'envoyées lot par lot. La sérialisation coûtait environ 1,3 s par million de lignes, ce qui annulait le gain
de la régularité.

## Tests et non-régression

- 104 tests passent ; `flake8 offre_realisee` ne signale rien.
- Sorties CSV comparées au code d'avant numba (lui-même identique à l'ancien code octet par octet) : à 1 et 8
  processus sur 7 jours (26 fichiers), tout est identique, sauf `SCORE_DE_CONFORMITE` en ponctualité qui diffère d'au plus
  2e-12 (ordre de sommation des flottants du `groupby.sum()`, sans effet sur les taux) ; 13 fichiers de régularité
  identiques octet par octet. Le score numba est identique à l'ancien sur 600 matrices aléatoires, bornes incluses.
- Tests ajoutés : répartition en lots, ordre stable, cas vides, règle jours/lots
  (cas limite jours = processus), passage de `--n-thread` dans les deux mesures, règles de priorité du score
  (terminus en avance, passage avant le précédent). Des mutations injectées (tri retiré,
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
  jour est plus rapide (pipeline complet : 6,3 s à 8 processus contre 3,4 s à 4 processus ; calcul seul : 1,33 s contre 1,10 s).
- Un lot ne peut pas être plus petit que la plus grosse ligne de transport.
- Mémoire non mesurée en mode lots (les données peuvent être copiées dans chaque processus selon la méthode de création).
- Mesures faites sur une machine partagée : les temps varient d'une session à l'autre ; les gains sont des rapports
  mesurés dans une même session.
- Les anciens chiffres de gain par optimisation (version précédente de ce document) ont été retirés : les versions
  intermédiaires n'existent plus, ils ne sont pas reproductibles.

**Reste à faire :** comparer les sorties, et les temps, sur des données réelles.
