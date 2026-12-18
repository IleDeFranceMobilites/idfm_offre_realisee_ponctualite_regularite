# Optimisation du calcul des mesures QS

Sur 1,19 million de lignes, le traitement complet (mesure et agrégation) passe d'environ **175 s à 12 s (× 14)**,
avec des CSV de sortie identiques octet par octet.

## Cause

Les mesures étaient calculées arrêt par arrêt avec pandas : des DataFrames créés, triés et concaténés des milliers de
fois par jour. Le coût venait de ces opérations répétées, pas des calculs eux-mêmes.

## Principe

Faire les calculs par arrêt sur des tableaux NumPy, puis construire les DataFrames une seule fois pour tous les arrêts.

## Gains

Calcul d'une journée (170 000 lignes) : **22,8 s → 1,8 s**. Optimisations appliquées une à une :

| Optimisation                                          | Mesure       | Gain    |
|:------------------------------------------------------|:-------------|--------:|
| Scores calculés en une passe pour tous les arrêts     | Régularité   |   9,4 s |
| Un seul DataFrame au lieu d'un par arrêt              | Ponctualité  |   5,6 s |
| Calcul par arrêt en NumPy                             | Ponctualité  |   3,3 s |
| Association théorique / réelle en NumPy               | Régularité   |   2,4 s |
| Détection de la haute fréquence vectorisée            | Les deux     |  ~0,6 s |
| Arrêts non desservis filtrés sans `groupby.filter`    | Les deux     |  ~0,2 s |

L'algorithme d'assignation (`linear_sum_assignment`) et les règles de calcul sont inchangés.

## À grande échelle

Un mois synthétique de **87,9 millions de lignes** (31 jours, 500 lignes, 25 arrêts par ligne, 3 à 20 bus par heure) :

| Périmètre                          | Avant        | Après           |
|:-----------------------------------|:-------------|:----------------|
| 1 journée (2,8 millions de lignes) | **649 s**    | **29 s**        |
| 1 mois, 1 processus (estimation)   | ~5 h 35      | ~15 min         |
| 1 mois, 4 processus                | ~2 h (e)     | **5 min 26 s**  |

En gras : temps mesurés. Les mesures d'une journée sont identiques octet par octet avant et après. Les autres temps
sont estimés : 31 fois la journée sur 1 processus, et le même gain de parallélisme qu'« après » pour (e). Prévoir
environ 2 Go de mémoire par processus.

## Conditions de mesure (1,19 million de lignes)

- données **synthétiques** : 7 jours, 70 lignes, 1 processus, Python 3.12 ;
- les temps absolus varient fortement d'une session à l'autre (170 à 242 s avant, 12 à 18 s après) : ne comparer que
  des mesures d'une même session ;
- le gain de chaque étape dépend de l'ordre d'application.

## Non-régression

- les 22 CSV produits sont identiques avant, après, et à chaque étape intermédiaire ;
- les 93 tests passent et `flake8 offre_realisee` ne signale rien.

**Reste à faire :** comparer les sorties des deux versions sur une journée de données réelles.
