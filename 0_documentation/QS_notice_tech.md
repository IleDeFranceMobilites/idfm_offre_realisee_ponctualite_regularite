# Notice technique - Calcul des indicateurs de Qualité de Service

# Partie 1 - Structure des données

## 1. Données en entrée

### Format demandé aux transporteurs

Le format de livraison demandé aux transporteurs est le suivant. Il est plus large que ce dont le calcul de la qualité
de service a besoin : la granularité est le passage d'une course à un arrêt, avec son contexte (référentiel d'arrêt,
ordre dans la course, offre commandée).

| Nom de la colonne       | Type                | Description                                                                                             |
|:------------------------|:--------------------|:--------------------------------------------------------------------------------------------------------|
| LIGNE                   | string              | Le numéro de la ligne de bus/tram/train concernée.                                                      |
| DSP                     | string              | La délégation de service public à laquelle la ligne est rattachée.                                      |
| JOUR                    | date                | Le jour des données. Il sert de clé de partition des données préparées.                                 |
| SENS_ID                 | 0 ou 1              | Le sens du déplacement sur la ligne.                                                                    |
| ARRET                   | string              | Le nom unique de l'arrêt. Si un arrêt est sur plusieurs lignes, le nom doit être le même.               |
| ORDRE                   | int                 | La position de l'arrêt dans la course.                                                                  |
| IS_TERMINUS             | boolean             | "False" si l'arrêt n'est pas le terminus de la course, "True" s'il s'agit du terminus.                  |
| ZDA_NAME                | string              | Le nom de la zone d'arrêt du référentiel.                                                               |
| ZDA_ID                  | string              | L'identifiant de la zone d'arrêt du référentiel.                                                        |
| LIGNE_NAME              | string              | Le nom commercial de la ligne.                                                                          |
| COURSE_ID               | string              | L'identifiant unique de la course théorique.                                                            |
| HEURE_DEPART_COMMANDEE  | datetime64[ns, UTC] | L'heure de départ de l'arrêt telle que commandée dans l'offre.                                          |
| HEURE_DEPART_THEORIQUE  | datetime64[ns, UTC] | L'heure théorique de départ de l'arrêt. Non renseignée au terminus d'arrivée.                           |
| HEURE_DEPART_REELLE     | datetime64[ns, UTC] | L'heure réelle de départ de l'arrêt. Non renseignée au terminus d'arrivée.                              |
| HEURE_ARRIVEE_COMMANDEE | datetime64[ns, UTC] | L'heure d'arrivée à l'arrêt telle que commandée dans l'offre.                                           |
| HEURE_ARRIVEE_THEORIQUE | datetime64[ns, UTC] | L'heure théorique d'arrivée à l'arrêt.                                                                  |
| HEURE_ARRIVEE_REELLE    | datetime64[ns, UTC] | L'heure réelle d'arrivée à l'arrêt.                                                                     |
| ELIGIBLE_DECALAGE       | boolean             | Indicateur de décalage fourni par le transporteur.                                                      |
| PASSAGE_EVALUABLE       | boolean             | "True" si le passage doit être pris en compte dans le calcul de la qualité de service.                  |

Ce format est plus large que celui attendu en entrée de l'algorithme de calcul des indicateurs, décrit ci-dessous.

### Format des données
Ce code a été implémenté à partir d'un format de données en entrée dont toutes les colonnes sont nécessaires.
Les fichiers en entrée doivent être au format parquet. La granularité des fichiers est au jour (1 fichier par jour).
La partie "Arborescence" de la notice vous donnera l'organisation de ces fichiers dans les dossiers adéquats.
Ci-dessous, un descriptif des colonnes nécessaires pour l'exécution du code :

| Nom de la colonne | Type                | Description                                                                                                                             |
|:------------------|:--------------------|:----------------------------------------------------------------------------------------------------------------------------------------|
| LIGNE             | string              | Le numéro de la ligne de bus/tram/train concernée.                                                                                      |
| SENS              | string              | Le sens du déplacement sur la ligne. Le format des valeurs peut être `[arrêt_départ]->[terminus]` (ex : "VIL->RAM") ou l'identifiant de sens ("0" ou "1") : cette colonne ne sert que de clé de regroupement. Les données issues de l'étape de préparation contiennent l'identifiant de sens. |
| ARRET             | string              | Le nom unique de l'arrêt. Si un arrêt est sur plusieurs lignes, le nom doit être le même.                                               |
| COURSE_ID         | string              | L'identifiant unique de la course théorique. Il sert à compter le nombre de courses théoriques par ligne et par jour.                   |
| HEURE_THEORIQUE   | datetime64[ns, UTC] | L'heure théorique de passage du bus/tram/train. Les valeurs de cette colonne doivent être au format datetime et sous la timezone "UTC". |
| HEURE_REELLE      | datetime64[ns, UTC] | L'heure réelle de passage du bus/tram/train. Les valeurs de cette colonne doivent être au format datetime et sous la timezone "UTC".    |
| IS_TERMINUS       | boolean             | "False" si l'arrêt n'est pas le terminus de la course, "True" s'il s'agit du terminus.                                                  |

Les fichiers sont partitionnés par jour : la valeur du jour est portée par le nom du dossier de partition
"JOUR=AAAA-MM-JJ" (voir la partie "Arborescence") et n'a donc pas à figurer dans le fichier lui-même.

### Préparation des données brutes

Les données livrées par les transporteurs ne sont pas directement au format décrit ci-dessus : les heures de passage y
sont séparées en heure de départ et heure d'arrivée, et une colonne indique si le passage est évaluable. L'étape de
préparation (`--preparation`) transforme ces données brutes au format attendu, à partir d'un fichier parquet par jour.

#### Colonnes conservées par la préparation

**Toutes ces colonnes ne sont pas conservées** : la préparation ne garde que celles qui interviennent dans le calcul
des indicateurs, et produit les 7 colonnes du format d'entrée décrit plus haut. Le fichier livré peut donc contenir des
colonnes supplémentaires, elles sont simplement ignorées.

| Colonne livrée                                      | Devenir dans la préparation                                                        |
|:----------------------------------------------------|:-----------------------------------------------------------------------------------|
| JOUR                                                | Clé de partition des données préparées ("JOUR=AAAA-MM-JJ").                        |
| LIGNE, ARRET, COURSE_ID, IS_TERMINUS                | Reprises telles quelles : ce sont les clés de regroupement et de calcul du score.  |
| SENS_ID                                             | Devient `SENS`, converti en chaîne de caractères : le sens vaut donc "0" ou "1" dans les données préparées et dans les fichiers de sortie. |
| HEURE_DEPART_THEORIQUE, HEURE_ARRIVEE_THEORIQUE     | Fusionnées en `HEURE_THEORIQUE`.                                                   |
| HEURE_DEPART_REELLE, HEURE_ARRIVEE_REELLE           | Fusionnées en `HEURE_REELLE`.                                                      |
| PASSAGE_EVALUABLE                                   | Utilisée comme filtre, puis abandonnée.                                            |
| DSP                                                 | Non conservée par l'étape de préparation : `DSP` n'est pas supprimée du package, c'est une colonne optionnelle (non obligatoire) du format d'entrée de l'algorithme qui sert, si elle est renseignée, à filtrer les données et à ranger les fichiers de sortie par DSP. Si vous utilisez l'étape de préparation et voulez bénéficier de ce filtrage, il faut l'ajouter vous-même après la préparation. |
| HEURE_DEPART_COMMANDEE, HEURE_ARRIVEE_COMMANDEE     | Non conservées : le score compare le réel au théorique, l'offre commandée n'entre pas dans le calcul. |
| ORDRE, ZDA_NAME, ZDA_ID, LIGNE_NAME                 | Non conservées : informations de contexte et de référentiel, sans effet sur le score. |
| ELIGIBLE_DECALAGE                                   | Non conservée : ne relève pas du calcul de la qualité de service.                  |

#### Transformation appliquée

1. **Filtre des passages évaluables** : seules les lignes dont `PASSAGE_EVALUABLE` vaut "True" sont conservées. Un
   passage non renseigné n'est pas évaluable.
2. **Fusion des heures de départ et d'arrivée** : `HEURE_THEORIQUE` vaut `HEURE_DEPART_THEORIQUE` si cette heure est
   renseignée, sinon `HEURE_ARRIVEE_THEORIQUE`. La même règle s'applique à `HEURE_REELLE`. C'est le cas du terminus
   d'arrivée, où le véhicule n'a pas d'heure de départ : c'est bien son heure d'arrivée qui est évaluée.
3. **Localisation en UTC** : les heures brutes naïves sont localisées en UTC sans conversion, pour obtenir le type
   `datetime64[ns, UTC]` attendu. Les heures déjà localisées sont converties en UTC.
4. **Sens** : `SENS` reprend `SENS_ID`, converti en chaîne de caractères.
5. **Sélection des colonnes** : voir le tableau ci-dessus.

Les heures nulles sont conservées, car elles portent une information utilisée par le calcul des mesures : une heure
théorique nulle correspond à un passage réel non prévu, et une heure réelle nulle à une absence de données (situation
inacceptable).


## 2. Données en sortie

Tous les fichiers de sortie sont au format csv de sorte à faciliter l'analyse (sous excel par exemple).

### Format des données - Ponctualité
Les colonnes sont présentées ci-dessous dans l'ordre dans lequel elles apparaissent dans les fichiers de sortie.

| Nom de la colonne                                           | Type   | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
|:------------------------------------------------------------|:-------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| LIGNE                                                       | string | Le numéro de la ligne de bus/tram/train concernée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| NOMBRE_COURSES_THEORIQUES                                   | int64  | Nombre de courses théoriques distinctes (COURSE_ID uniques ayant un horaire théorique) sur la période analysée. À la différence de NOMBRE_PASSAGES_THEORIQUES, une course n'est comptée qu'une fois quel que soit son nombre d'arrêts.                                                                                                                                                                                                                                                                                                             |
| NOMBRE_PASSAGES_THEORIQUES                                  | int64  | Nombre de passages théoriques total sur la période analysée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| NOMBRE_PASSAGES_REELS                                       | int64  | Nombre de passages réels total sur la période analysée. Ce nombre peut-être inférieur au nombre de passages théoriques, à de rares occasions il peut être supérieur.                                                                                                                                                                                                                                                                                                                                                                               |
| NOMBRE_MESURES_REELLES                                      | int64  | Nombre d'intervalles réels mesurés sur la période analysée. Il est égal à NOMBRE_PASSAGES_REELS moins, pour chaque arrêt, son premier passage réel assigné de la période analysée, qui n'a pas de passage précédent et donc aucun intervalle. À la différence de la régularité, ce premier passage a bien un score de ponctualité valide (il n'est pas forcé "conforme") : il reste exclu de NOMBRE_MESURES_REELLES uniquement par cohérence avec la régularité, où le premier passage d'un arrêt n'a par construction aucun intervalle mesurable. |
| NON_PASSAGE_ARRET                                           | int64  | Nombre de passages prévus mais non réalisés : NOMBRE_PASSAGES_THEORIQUES - NOMBRE_PASSAGES_REELS.                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| AVANCE_CONFORME                                             | int64  | La somme des situations de conformité avance (<1 minutes d'avance)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| RETARD_CONFORME                                             | int64  | La somme des situations de conformité retard (retard <5 min pour une fréquence basse et <3min pour une fréquence haute)                                                                                                                                                                                                                                                                                                                                                                                                                            |
| RETARD_75_CONFORME                                          | int64  | Le détail de SEMI_CONFORME en haute fréquence : le nombre de passages entre 3 et 6 min de retard, qui valent 0.75 point chacun.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| RETARD_50_CONFORME                                          | int64  | Le détail de SEMI_CONFORME en basse fréquence : le nombre de passages entre 5 et 10 min de retard, qui valent 0.5 point chacun.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| SEMI_CONFORME                                               | int64  | La somme des situations de retard rapportant encore des points (entre 5 et 10 min de retard pour une fréquence basse et entre 3 et 12 min pour une fréquence haute). Égal à RETARD_75_CONFORME + RETARD_50_CONFORME + RETARD_25_CONFORME.                                                                                                                                                                                                                                                                                                          |
| RETARD_25_CONFORME                                          | int64  | Le détail de SEMI_CONFORME en haute fréquence : le nombre de passages entre 6 et 12 min de retard, qui valent 0.25 point chacun.                                                                                                                                                                                                                                                                                                                                                                                                                   |
| RETARD_NON_CONFORME                                         | int64  | Le détail de NON_CONFORME en basse fréquence : le nombre de passages entre 10 et 15 min de retard, qui valent 0 point chacun.                                                                                                                                                                                                                                                                                                                                                                                                                      |
| NON_CONFORME                                                | int64  | Le nombre de situations de non conformité, qui ne rapportent aucun point (entre 10 et 15 minutes de retard pour une fréquence basse). Égal à RETARD_NON_CONFORME.                                                                                                                                                                                                                                                                                                                                                                                  |
| SCORE_DE_CONFORMITE                                         | float  | La somme de l'ensemble des scores de conformité obtenus par arrêt et par course sur la ligne pour la période analysée et selon les règles de calcul précisées dans le cahier des charges.                                                                                                                                                                                                                                                                                                                                                          |
| SITUATION_INACCEPTABLE_RETARD                               | int64  | Le nombre de courses ayant au moins un retard >12min ou 15min selon la fréquence de la ligne. Plafonné à 1 SI par course, déclenchée dès le premier arrêt en retard inacceptable.                                                                                                                                                                                                                                                                                                                                                                  |
| SITUATION_INACCEPTABLE_AVANCE                               | int64  | Le nombre de SI causées par une avance >2min.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| SITUATION_INACCEPTABLE_THEORIQUE_SANS_HORAIRE_REEL_ATTRIBUE | int64  | Le nombre de courses ayant au moins un horaire de passage réel absent (face à un horaire de passage théorique renseigné). Plafonné à 1 SI par course, déclenchée dès le premier arrêt manquant.                                                                                                                                                                                                                                                                                                                                                    |
| SITUATION_INACCEPTABLE_TOTAL                                | int64  | La somme de l'ensemble des SI pour la ligne et la période analysée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| TAUX_DE_CONFORMITE                                          | float  | Le score de conformité / nombre de passages théoriques * 100.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| TAUX_DE_SITUATION_INNACEPTABLE                              | float  | Le nombre de SI total/ nombre de passages théoriques * 100. *(mesure journalière uniquement)*                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| TAUX_ABSENCE_DE_DONNEES                                     | float  | (Le nombre de passages théoriques - le nombre de passages réels) / le nombre de passages théoriques * 100.                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| TAUX_DE_REMONTEE_SAE                                        | float  | Le nombre de passage réel / nombre de passages théoriques * 100. *(mesure journalière uniquement)*                                                                                                                                                                                                                                                                                                                                                                                                                                                 |

Les colonnes de conformité (AVANCE_CONFORME, RETARD_CONFORME, RETARD_75_CONFORME, RETARD_50_CONFORME, SEMI_CONFORME,
RETARD_25_CONFORME, RETARD_NON_CONFORME, NON_CONFORME) sont des dénombrements de passages : elles sont sommées lors des
agrégations, comme le nombre de courses théoriques, NOMBRE_MESURES_REELLES et les situations inacceptables. Les
colonnes TAUX_DE_SITUATION_INNACEPTABLE et TAUX_DE_REMONTEE_SAE ne sont présentes que dans les mesures journalières et
ne sont pas recalculées dans les fichiers agrégés.

### Format des données - Régularité

<<<<<<< Updated upstream
| Nom de la colonne                      | Type   | Description                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
|:---------------------------------------|:-------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| LIGNE                                  | string | Le numéro de la ligne de bus/tram/train concernée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| NOMBRE_COURSES_THEORIQUES              | int64  | Nombre de courses théoriques distinctes (COURSE_ID uniques ayant un horaire théorique) sur la période analysée. À la différence de NOMBRE_PASSAGES_THEORIQUES, une course n'est comptée qu'une fois quel que soit son nombre d'arrêts.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| NOMBRE_PASSAGES_THEORIQUES             | int64  | Nombre de passages théoriques total sur la période analysée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| NOMBRE_PASSAGES_REELS                  | int64  | Nombre de passages réels total sur la période analysée. Ce nombre peut-être inférieur au nombre de passages théoriques, à de rares occasions il peut être supérieur.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| NOMBRE_MESURES_REELLES                 | int64  | Nombre d'intervalles réels mesurés : le nombre d'intervalles entre deux passages réels consécutifs sur lesquels un score de régularité a effectivement pu être calculé (et non un nombre de passages). Il est égal à NOMBRE_PASSAGES_REELS moins, pour chaque arrêt, son premier passage de la période analysée (qui n'a pas de passage précédent permettant de calculer un intervalle, cf. partie 3). Ce premier passage reste compté dans NOMBRE_PASSAGES_REELS et rapporte 1 point à SCORE_DE_CONFORMITE (il est forcé "conforme" par convention), mais ne correspond à aucune mesure d'intervalle effective : NOMBRE_MESURES_REELLES donne ainsi le volume réel de données sur lequel portent les résultats détaillés (SEMI_CONFORME, NON_CONFORME, situations inacceptables). |
| NON_PASSAGE_ARRET                      | int64  | Nombre de passages prévus mais non réalisés : NOMBRE_PASSAGES_THEORIQUES - NOMBRE_PASSAGES_REELS.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| SCORE_DE_CONFORMITE                    | float  | La somme de l'ensemble des scores de conformité obtenus par arrêt et par course sur la ligne pour la période analysée et selon les règles de calcul précisées dans le cahier des charges.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| SEMI_CONFORME                          | int64  | Le nombre d'intervalles semi-conformes (score de 0.65) sur la ligne pour la période analysée.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| NON_CONFORME                           | int64  | Le nombre d'intervalles dont le score vaut 0 hors situation inacceptable. Le barème de la régularité ne comportant pas un tel palier, cette colonne vaut toujours 0 (cf. partie 3).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| SITUATION_INACCEPTABLE_TRAIN_DE_BUS    | int64  | Le nombre de SI causées par un train de bus (moins de 1min30 d'écart avec le passage du bus précédent).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| SITUATION_INACCEPTABLE_ECART_IMPORTANT | int64  | Le nombre de SI causées par un écart important avec le passage du bus précédent (plus de 2 fois l'écart théorique avec le bus précédent).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| SITUATION_INACCEPTABLE_CAPACITE_D_EMPORT | int64 | Le nombre de SI causées par un dépassement de la capacité d'emport. Le mode de calcul n'est pas encore arrêté : cette colonne est pour le moment toujours à 0.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| SITUATION_INACCEPTABLE_TOTAL           | int64  | La somme de l'ensemble des SI pour la ligne et la période analysée (train de bus + écart important + capacité d'emport).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| TAUX_DE_CONFORMITE                     | float  | Le score de conformité / nombre de passages théoriques * 100.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| TAUX_ABSENCE_DE_DONNEES                | float  | (Le nombre de passages théoriques - le nombre de passages réels) / le nombre de passages théoriques * 100.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
=======
| Nom de la colonne                      | Type   | Description                                                                                                                                                                               |
|:---------------------------------------|:-------|:------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| LIGNE                                  | string | Le numéro de la ligne de bus/tram/train concernée.                                                                                                                                        |
| NOMBRE_COURSES_THEORIQUES              | int64  | Nombre de courses théoriques distinctes (COURSE_ID uniques ayant un horaire théorique) sur la période analysée. À la différence de NOMBRE_PASSAGES_THEORIQUES, une course n'est comptée qu'une fois quel que soit son nombre d'arrêts. |
| NOMBRE_PASSAGES_THEORIQUES             | int64  | Nombre de passages théoriques total sur la période analysée.                                                                                                                              |
| NOMBRE_PASSAGES_REELS                  | int64  | Nombre de passages réels total sur la période analysée. Ce nombre peut-être inférieur au nombre de passages théoriques, à de rares occasions il peut être supérieur.                       |
| NOMBRE_MESURES_REELLES                 | int64  | Le nombre d'intervalles réels sur lesquels un score de régularité a effectivement pu être calculé. Il est égal à NOMBRE_PASSAGES_REELS moins, pour chaque arrêt, son premier passage de la période analysée (qui n'a pas de passage précédent permettant de calculer un intervalle, cf. partie 3). Ce premier passage reste compté dans NOMBRE_PASSAGES_REELS et rapporte 1 point à SCORE_DE_CONFORMITE (il est forcé "conforme" par convention), mais ne correspond à aucune mesure d'intervalle effective : NOMBRE_MESURES_REELLES donne ainsi le volume réel de données sur lequel portent les résultats détaillés, et vaut CONFORME + SEMI_CONFORME + NON_CONFORME + SITUATION_INACCEPTABLE_TRAIN_DE_BUS + SITUATION_INACCEPTABLE_ECART_IMPORTANT. |
| NON_PASSAGE_ARRET                      | int64  | Nombre de passages prévus mais non réalisés : NOMBRE_PASSAGES_THEORIQUES - NOMBRE_PASSAGES_REELS.                                                                                          |
| SCORE_DE_CONFORMITE                    | float  | La somme de l'ensemble des scores de conformité obtenus par arrêt et par course sur la ligne pour la période analysée et selon les règles de calcul précisées dans le cahier des charges. |
| CONFORME                               | int64  | Le nombre d'intervalles conformes (score de 1) sur la ligne pour la période analysée. Le premier passage de chaque arrêt, forcé à "conforme" par convention, n'est pas compté : il rapporte 1 point à SCORE_DE_CONFORMITE sans correspondre à un intervalle mesuré. |
| SEMI_CONFORME                          | int64  | Le nombre d'intervalles semi-conformes (score de 0.65) sur la ligne pour la période analysée.                                                                                             |
| NON_CONFORME                           | int64  | Le nombre d'intervalles dont le score vaut 0 hors situation inacceptable. Le barème de la régularité ne comportant pas un tel palier, cette colonne vaut toujours 0 (cf. partie 3).         |
| SITUATION_INACCEPTABLE_TRAIN_DE_BUS    | int64  | Le nombre de SI causées par un train de bus (moins de 1min30 d'écart avec le passage du bus précédent).                                                                                    |
| SITUATION_INACCEPTABLE_ECART_IMPORTANT | int64  | Le nombre de SI causées par un écart important avec le passage du bus précédent (plus de 2 fois l'écart théorique avec le bus précédent).                                                      |
| SITUATION_INACCEPTABLE_CAPACITE_D_EMPORT | int64 | Le nombre de SI causées par un dépassement de la capacité d'emport. Le mode de calcul n'est pas encore arrêté : cette colonne est pour le moment toujours à 0.                               |
| SITUATION_INACCEPTABLE_TOTAL           | int64  | La somme de l'ensemble des SI pour la ligne et la période analysée (train de bus + écart important + capacité d'emport).                                                                       |
| TAUX_DE_CONFORMITE                     | float  | Le score de conformité / nombre de passages théoriques * 100.                                                                                                                                  |
| TAUX_ABSENCE_DE_DONNEES                | float  | (Le nombre de passages théoriques - le nombre de passages réels) / le nombre de passages théoriques * 100.                                                                                     |
>>>>>>> Stashed changes

Comme pour la ponctualité, CONFORME, SEMI_CONFORME et NON_CONFORME sont des dénombrements d'intervalles et sont sommés lors des
agrégations, de même que NOMBRE_COURSES_THEORIQUES et NOMBRE_MESURES_REELLES.

### Les niveaux d'aggrégation
Afin d'analyser plus finement certaines périodes et certaines situation, nous avons mis en place 3 niveaux d'aggrégation :
- par jour
- par mois
- par période
- par période et type de journée (semaine, samedi, dimanche, vacances scolaires/plein trafic/été)
- par année
- par année et type de journée (semaine ou weekend)

Le calendrier qui a permi de déterminer les vacances scolaires, le plein trafic et les vacances d'été est disponible
ci-dessous :

**Vacances scolaires :**
- 01/01/2023 - 02/01/2023
- 19/02/2023 - 05/03/2023
- 23/04/2023 - 06/05/2023
- 01/09/2023 - 03/09/2023
- 22/10/2023 - 05/11/2023
- 24/12/2023 - 31/12/2023

**Été :**
- 01/07/2023 - 31/08/2023

**Plein trafic :**
- 03/01/2023 - 18/02/2023
- 06/03/2023 - 22/04/2023
- 09/05/2023 - 30/06/2023
- 04/09/2023 - 21/10/2023
- 06/11/2023 - 23/12/2023

## 3. Arborescence

Le code a été implémenté suivant une arborescence définie. Les données d'entrée doivent être divisées par jour et par
ligne et placées dans le dossier "**silver**" et dans le sous-sous-dossier "JOUR=AAAA-MM-JJ" correspondant au jour des
données. Le dossier "**gold**" contiendra les données de sortie. La création des dossiers pour ranger les fichiers de
sortie est automatique.

├── **sources**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── offre_realisee\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── config\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;── domain\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── infrastructure

├── **data**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── **silver**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── offre_realisee.parquet\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── JOUR=AAAA-MM-JJ\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── *ligne_AAAA-MM-JJ.parquet*\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── **gold**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── ponctualite\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── *mesure_ponctualite_AAAA_MM_JJ.csv*\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── regularite\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── *mesure_regularite_AAAA_MM_JJ.csv*\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── **platinum**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── by_month\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── ponctualite\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── *mesure_ponctualite_AAAA_MM.csv*\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── regularite\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── *mesure_regularite_AAAA_MM.csv*\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── by_period\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── by_period_weekdays\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── by_period_weekdays_window\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── by_year\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── by_year_weekdays

# Partie 2 - Lancer le code

## Structure du code

Le code est organisé selon l'architecture hexagonal.
- Les fonctions "principales" sont rangées dans le sous-dossier **usecases**.
- Les fonctions "secondaires", qui peuvent être appelées dans les "principales" sont rangées dans le sous-dossier
**entities**.
- Les variables sont définies dans les fichiers de configuration contenus dans le dossier **config**.
- Et enfin les fonctions relatives à l'infrastructure sont rangées dans le dossier **infrastructure**.

├── **sources**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── **offre_realisee**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── config\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── domain\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── entities\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── port\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── usecases\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;├── infrastructure

## Calculer les indicateurs de Qualité de Service

### Installer le package Python
```console
git clone git@ssh.dev.azure.com:v3/IDFM-AZURE/Data%20Analytics/idfm_offre_realisee_qualite_de_service
cd idfm_offre_realisee_qualite_de_service
pip install .
```

### Executer le module sur des données locales

#### Structure des données
Placer vos données dans un dossier respectant la structure définie.

Le code a été implémenté en suivant une structure de répertoire définie. Les données d'entrée doivent être un fichier parquet nommé "**input-file-name**" partitionné par jour "JOUR=AAAA-MM-JJ" en fonction du jour des données. Le dossier "**output**" contiendra les données de sortie. La création de dossiers pour organiser les fichiers de sortie est automatique.

Le dossier "**input-brute-path**" ne concerne que l'étape de préparation (`--preparation`) : il contient les données
brutes livrées par le transporteur, à raison d'un fichier par jour dont le nom est construit à partir de la date. La
préparation alimente le dossier d'entrée "input" à partir de ces fichiers.

│─ **data-path**\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│─ input_brute\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│─ *offre_realisee_brute_AAAA-MM-JJ.parquet*\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│─ input\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│─ input-file-name\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│─ JOUR=AAAA-MM-JJ\
│&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;│─ output

Les valeurs suivantes peuvent être modifiées en fonction de la structure de votre répertoire :
- data-path
- input (Valeur par défaut: "input")
- output (Valeur par défaut: "output")
- input-file-name (Valeur par défaut: "offre_realisee.parquet")
- input-brute-path (Valeur par défaut: "input_brute")
- input-brute-file-name-pattern (Valeur par défaut: "offre_realisee_brute_%Y-%m-%d.parquet")


#### Préparer des données brutes transporteur

Cette étape ne concerne que les données au format de livraison transporteur (voir "Préparation des données brutes" en
partie 1). Si vos fichiers sont déjà au format d'entrée attendu, passez directement à l'exemple d'exécution ci-dessous.

##### Où placer les fichiers bruts

La préparation cherche **un fichier par jour**, à un chemin entièrement déterminé par la date traitée :

```
<data-path>/<input-brute-path>/<input-brute-file-name-pattern appliqué à la date>
```

`input-brute-file-name-pattern` est un patron au format **strftime** : `%Y` est remplacé par l'année sur 4 chiffres,
`%m` par le mois sur 2 chiffres et `%d` par le jour sur 2 chiffres. Avec les valeurs par défaut
(`input_brute` et `offre_realisee_brute_%Y-%m-%d.parquet`), traiter le 27 septembre 2023 revient à lire :

```
./data/input_brute/offre_realisee_brute_2023-09-27.parquet
```

Il n'y a donc **rien à renommer** si vous adaptez les deux options au nommage de vos livraisons. Quelques exemples :

| Fichier livré                                | Options à passer                                                                                     |
|:---------------------------------------------|:-----------------------------------------------------------------------------------------------------|
| `data/input_brute/offre_realisee_brute_2023-09-27.parquet` | aucune (valeurs par défaut)                                                             |
| `data/input-brute/offre_realisee_brute_2026_10_09.parquet` | `--input-brute-path=input-brute --input-brute-file-name-pattern='offre_realisee_brute_%Y_%m_%d.parquet'` |
| `data/livraisons/OR_20261009.parquet`        | `--input-brute-path=livraisons --input-brute-file-name-pattern='OR_%Y%m%d.parquet'`                   |

Pensez à placer le patron entre guillemets simples pour éviter que le shell n'interprète les `%`.

Chaque fichier doit contenir les colonnes listées dans "Format demandé aux transporteurs" ; les colonnes
supplémentaires sont ignorées. La valeur de `JOUR` dans le fichier doit correspondre à la date de son nom : c'est
`JOUR` qui détermine la partition de sortie, pas le nom du fichier.

##### Lancer la préparation

`--preparation` est **désactivée par défaut** : il faut l'ajouter explicitement. En la combinant avec `--no-mesure` et
`--no-aggregation`, on exécute la préparation seule, ce qui permet de contrôler son résultat avant de calculer les
indicateurs :

```console
offre_realisee
    --data-path=./data
    --start-date=2026-10-09
    --end-date=2026-10-09
    --preparation --no-mesure --no-aggregation
```

Et avec un nommage de livraison différent du nommage par défaut :

```console
offre_realisee
    --data-path=./data
    --start-date=2026-10-09
    --end-date=2026-10-09
    --preparation --no-mesure --no-aggregation
    --input-brute-path=input-brute
    --input-brute-file-name-pattern='offre_realisee_brute_%Y_%m_%d.parquet'
```

Une fois le résultat vérifié, la préparation s'enchaîne avec le calcul dans un seul appel — par exemple la ponctualité
seule :

```console
offre_realisee
    --data-path=./data
    --start-date=2026-10-09
    --end-date=2026-10-09
    --preparation --mesure --ponctualite --no-regularite --no-aggregation
```

Sur une plage de plusieurs jours, `--n-thread` répartit les journées sur plusieurs processus en parallèle (valeur par
défaut : 1, soit un traitement séquentiel).

##### Ce que produit la préparation

Pour chaque jour traité, un fichier est écrit dans la partition correspondante du dossier d'entrée :

```
<data-path>/<input-path>/<input-file-name>/JOUR=2026-10-09/part-20261009.parquet
```

La colonne `JOUR` n'est pas écrite dans le fichier : elle est portée par le nom du dossier de partition et réinjectée à
la lecture. Le nom du fichier étant construit à partir de la date, **rejouer la préparation d'une journée écrase son
propre résultat** sans créer de doublons : on peut relancer une journée autant de fois que nécessaire, par exemple après
réception d'une livraison corrigée.

##### Incidents fréquents

| Symptôme                                                                        | Cause et correction                                                                                  |
|:--------------------------------------------------------------------------------|:-----------------------------------------------------------------------------------------------------|
| `No raw data to process for AAAA-MM-JJ` dans les logs                           | Aucun fichier au chemin attendu pour ce jour. La journée est ignorée sans erreur : vérifier `--input-brute-path` et `--input-brute-file-name-pattern`. Ce comportement permet de lancer une plage plus large que les livraisons disponibles. |
| `ValueError: Colonnes absentes des données brutes d'offre réalisée : [...]`      | Une colonne requise manque dans le fichier livré. Les colonnes manquantes sont listées dans le message. |
| `ValueError: La colonne PASSAGE_EVALUABLE doit être booléenne`                   | La colonne est livrée en texte ou en nombre. Elle doit être de type booléen, sans quoi toute valeur non vide — y compris "false" — serait interprétée comme vraie. |
| `No evaluable data to save for AAAA-MM-JJ`                                      | Aucune ligne du fichier n'a `PASSAGE_EVALUABLE` à "True" : rien n'est écrit pour cette journée.       |
| La préparation réussit, mais le calcul des mesures produit un fichier `*_error.csv` | La préparation ne contrôle pas le contenu des colonnes conservées. Si `ARRET` ou `SENS` comporte des valeurs nulles, le calcul des indicateurs s'interrompt sur la journée et écrit un fichier d'erreur. C'est un défaut de la livraison, à faire corriger par le transporteur. |

#### Exemple d'execution
```console
offre_realisee
    --data-path=<dossier-racine-des-donnees>
    --start-date=YYYY-MM-DD
    --end-date=YYYY-MM-DD
    --input-path=<chemin-relatif-du-dossier-des-donnees-en-entree>
    --output-path=<chemin-relatif-du-dossier-des-donnees-en-sortie>
    --input-file-name=<nom-du-fichier-de-donnees-en-entree>
    --n-thread=<nombre-de-thread-d'execution-parallèle>
```

Cette commande permet de calculer et d'agréger les statistiques de qualite de service entre la date de début (start-date) et la date de fin (end-date).

Des paramètres supplémentaires peuvent être ajoutés pour exécuter le script sur :
- la préparation, la mesure ou l’agrégation uniquement
- la ponctualité ou la régularité uniquement

Par défaut la qualité de service est calculé par jour et agrégée par période pour la ponctualité et la régularité.

#### Plus de détails sur les paramètres d'execution du package

```console
$ offre_realisee -h

usage: offre_realisee [-h] [--telecharge-calendrier-scolaire | --no-telecharge-calendrier-scolaire]
                      [--preparation | --no-preparation] [--mesure | --no-mesure] [--aggregation | --no-aggregation]
                      [--ponctualite | --no-ponctualite] [--regularite | --no-regularite] --data-path DATA_PATH
                      --start-date START_DATE --end-date END_DATE [--input-path INPUT_PATH] [--output-path OUTPUT_PATH]
                      [--input-file-name INPUT_FILE_NAME] [--input-brute-path INPUT_BRUTE_PATH]
                      [--input-brute-file-name-pattern INPUT_BRUTE_FILE_NAME_PATTERN]
                      [--calendrier-scolaire-file-name CALENDRIER_SCOLAIRE_FILE_NAME]
                      [--periode-ete-start-date PERIODE_ETE_START_DATE] [--periode-ete-end-date PERIODE_ETE_END_DATE]
                      [--list-journees-exceptionnelles [LIST_JOURNEES_EXCEPTIONNELLES ...]] [--n-thread N_THREAD]

Calcul de la qualite de service.
Compute qs

options:
  -h, --help            show this help message and exit
  --telecharge-calendrier-scolaire, --no-telecharge-calendrier-scolaire
                        Télécharge le calendrier scolaire.
                         (Valeur par défaut: False)
                        Download holidays.
  --preparation, --no-preparation
                        Transforme les données brutes livrées par le transporteur au format attendu en entrée.
                         (Valeur par défaut: False)
                        Transform raw input data to the expected input format.
  --mesure, --no-mesure
                        Calcule la mesure par jour.
                         (Valeur par défaut: True)
                        Compute mesure by day. (default: True)
  --aggregation, --no-aggregation
                        Calcule l'agrégation des données journalières.
                         (Valeur par défaut: True)
                        Compute aggregation of daily mesures. (default: True)
  --ponctualite, --no-ponctualite
                        Calcule les statistiques (mesure ou aggregation) sur la ponctualité.
                         (Valeur par défaut: True)
                        Compute stats on ponctualite. (default: True)
  --regularite, --no-regularite
                        Calcule les statistiques (mesure ou aggregation) sur la régularité.
                         (Valeur par défaut: True)
                        Compute stats on regularite. (default: True)
  --data-path DATA_PATH
                        Chemin vers le dossier racine des données.
                        Path to the root folder of your data.
  --start-date START_DATE
                        Première date à traiter. Doit être au format : YYYY-MM-DD
                        First date to process. Must be in format: YYYY-MM-DD
  --end-date END_DATE   Dernière date à traiter. Doit être au format : YYYY-MM-DD
                        Last date to process. Must be in format: YYYY-MM-DD
  --input-path INPUT_PATH
                        Chemin relatif par rapport au 'data-path' vers le dossier d'entrée des données. (Valeur par défaut: input)
                        Relative path to input folder from data path. (default: input)
  --output-path OUTPUT_PATH
                        Chemin relatif par rapport au 'data-path' vers le dossier de sortie des données. (Valeur par défaut: output)
                        Relative path to output folder from data path. (default: output)
  --input-file-name INPUT_FILE_NAME
                        Nom du fichier de données d'entrée. (default: offre_realisee.parquet)
                        Input parquet file name. (default: offre_realisee.parquet)
  --input-brute-path INPUT_BRUTE_PATH
                        Chemin relatif par rapport au 'data-path' vers le dossier des données brutes livrées par le transporteur. (Valeur par défaut: input_brute)
                        Relative path to the raw input folder from data path. (default: input_brute)
  --input-brute-file-name-pattern INPUT_BRUTE_FILE_NAME_PATTERN
                        Patron du nom des fichiers de données brutes, au format strftime (un fichier par jour). (Valeur par défaut: offre_realisee_brute_%Y-%m-%d.parquet)
                        Raw input file name pattern, in strftime format (one file per day). (default: offre_realisee_brute_%Y-%m-%d.parquet)
  --calendrier-scolaire-file-name CALENDRIER_SCOLAIRE_FILE_NAME
                        Nom du fichier du referentiel du calendrier scolaire. (default: calendrier_scolaire.parquet)
                        School calendar parquet file name. (default: calendrier_scolaire.parquet)
  --periode-ete-start-date PERIODE_ETE_START_DATE
                        Première date de la periode d'été. Doit être au format : YYYY-MM-DD
                        Summer first date. Must be in format: YYYY-MM-DD
  --periode-ete-end-date PERIODE_ETE_END_DATE
                        Dernière date de la periode d'été. Doit être au format : YYYY-MM-DD
                        Summer last date. Must be in format: YYYY-MM-DD
  --list-journees-exceptionnelles [LIST_JOURNEES_EXCEPTIONNELLES ...]
                        Liste des dates des journées exceptionnelles à exclure des calculs agrégés. (Valeur par défaut: None)
                        Datetime list of exceptionnal days to exclude. (default: None)
  --n-thread N_THREAD   Nombre de threads en parallèle dans le calcul des mesures. (Valeur par défaut: 1)
                        Number of parallel threads. (default: 1)
```

# Partie 3: Calcul de qualite de service

## Fréquence

Dans le calcul de la qualité de service, on distingue les passages en haute fréquence et les passages en basse
fréquence, selon le nombre de passages théoriques au même arrêt par heure glissante : moins de 6 passages théoriques
par heure glissante correspond à la basse fréquence, 6 passages théoriques ou plus par heure glissante correspond à
la haute fréquence. En pratique, un passage à un arrêt sera considéré comme un passage de haute fréquence si, en
comptant ce passage et les cinq passages théoriques suivants du même arrêt (soit 6 passages), ceux-ci ont tous lieu
dans l'heure. Les cinq derniers passages sont donc systématiquement en basse fréquence.

## Nombre de courses théoriques

La colonne NOMBRE_COURSES_THEORIQUES est calculée de la même façon pour la ponctualité et pour la régularité : pour
chaque ligne et chaque jour, on compte le nombre de COURSE_ID distincts parmi les enregistrements ayant un horaire
théorique renseigné. Une course est donc comptée une seule fois, quel que soit le nombre d'arrêts qu'elle desserve,
contrairement à NOMBRE_PASSAGES_THEORIQUES qui compte les passages à l'arrêt.

Lors des agrégations (mois, période, année...), les nombres de courses théoriques journaliers sont additionnés.

## Ponctualite

### Calcul du score pour un passage théorique donné

Le score est calculé de la manière suivante pour chaque passage:

##### Haute fréquence
- Au le terminus de destination : Heure réelle <= Heure théorique - 1 min (une min d'avance ou plus)
    - Score = 1
- Pour les autres passages : Heure réelle <= Heure théorique - 1 min (une min d'avance ou plus)
    - Score = 0
    - Situation inacceptable avance
- Heure théorique - 1 min < Heure réelle <= Heure théorique + 3 min
    - Score = 1
- Heure théorique + 3 min < Heure réelle <= Heure théorique + 6 min
    - Score = 0.75
- Heure théorique + 6 min < Heure réelle < Heure théorique + 12 min
    - Score = 0.25
- Heure théorique + 12 min <= Heure réelle <= Heure théorique + 60 min
    - Score = 0
    - Situation inacceptable retard
- Heure théorique + 60 min < Heure réelle
    - Le trajet est considéré comme non affecté
    - Score = 0
    - Situation inacceptable absence
- Si le trajet n'est pas affecté
    - Score = 0
    - Situation inacceptable absence

##### Basse fréquence
- Au le terminus de destination : Heure réelle <= Heure théorique - 1 min (une min d'avance ou plus)
    - Score = 1
- Pour les autres passages : Heure réelle <= Heure théorique - 1 min (une min d'avance ou plus)
    - Score = 0
    - Situation inacceptable avance
- Heure théorique - 1 min < Heure réelle <= Heure théorique + 5 min
    - Score = 1
- Heure théorique + 5 min < Heure réelle <= Heure théorique + 10 min
    - Score = 0.5
- Heure théorique + 10 min < Heure réelle < Heure théorique + 15 min
    - Score = 0
- Heure théorique + 15 min <= Heure réelle <= Heure théorique + 60 min
    - Score = 0
    - Situation inacceptable retard
- Heure théorique + 60 min < Heure réelle
    - Le trajet est considéré comme non affecté
    - Score = 0
    - Situation inacceptable absence
- Si le trajet n'est pas affecté
    - Score = 0
    - Situation inacceptable absence

##### Correspondance entre les scores et les colonnes de sortie

Chaque palier de score est dénombré dans une colonne dédiée des fichiers de sortie, ce qui permet de retrouver le
détail du score par fréquence :

| Score | Haute fréquence                       | Basse fréquence                        |
|:------|:--------------------------------------|:---------------------------------------|
| 1     | RETARD_CONFORME / AVANCE_CONFORME     | RETARD_CONFORME / AVANCE_CONFORME      |
| 0.75  | RETARD_75_CONFORME (3 à 6 min)        | -                                      |
| 0.5   | -                                     | RETARD_50_CONFORME (5 à 10 min)        |
| 0.25  | RETARD_25_CONFORME (6 à 12 min)       | -                                      |
| 0     | -                                     | RETARD_NON_CONFORME (10 à 15 min)      |

SEMI_CONFORME regroupe tous les paliers qui rapportent encore des points, soit 0.75, 0.5 et 0.25
(RETARD_75_CONFORME + RETARD_50_CONFORME + RETARD_25_CONFORME) ; NON_CONFORME ne retient que le palier à 0 point, qui
n'existe qu'en basse fréquence (RETARD_NON_CONFORME). AVANCE_CONFORME dénombre les passages en avance de moins
d'une minute (jusqu'à l'heure théorique incluse) ainsi que les avances d'une minute ou plus au terminus de destination ;
RETARD_CONFORME dénombre les passages en retard dans la limite conforme (jusqu'à 3 min en haute fréquence, 5 min en
basse fréquence). Les situations inacceptables ne sont comptées dans aucune de ces colonnes.

### Comment les passages réels sont-ils associés aux passages théoriques à un arrêt ?

Pour chaque arrêt d'une ligne donnée

- Pour l'ensemble des heures réelles et théorique
- Le score détaillé ci-dessus est calculé pour chaque paire possible
- On utilise un algorithme ([Algorithme Hongrois](https://en.wikipedia.org/wiki/Hungarian_algorithm)) afin de trouver la
meilleur combinaison possible entre ces heures réelles et théoriques. La meilleur combinaison est définie comme suit:
    - Elle minimise les situations inacceptables
    - Pour un nombre équivalent de situations inacceptables elle favorise les situations inacceptables de retard sur
    les autres et les situations inacceptables d'avance sur celles d'absence
    - Enfin, une fois ces deux conditions remplies, on maximise le score total (la somme des scores)

### Calcul du score pour une ligne par jours

Le score final est calculé de la manière suivante :
- Le nombre de situations inacceptables retenu est celui de l'arrêt de la ligne en ayant généré le plus.
- Le score est égal à la somme des scores par arrêts divisée par la somme des passages théoriques par arrêts.


## Regularite

### Calcul du score pour un passage théorique donné

Le score est calculé par intervals, l'interval entre deux passages réels doit être au plus proche de l'interval
entre deux passages théoriques.

Le calcul du score de régularité n'est possible que pour les lignes ayant au moins un arrêt avec une en haute fréquence
dans la journée.

Le score est calculé de la manière suivante pour chaque passage:

Soit :
- « i » l’intervalle théorique entre la course précédente et la course étudiée
- « i’ » l’intervalle réel entre la course précédente et la course étudiée

Score :
- Si i’ est inférieur à 1’30
    - Score = 0
    - Situation inacceptable train de bus
- Si i’ est supérieur ou égal à 1’30 et inférieur ou égal à i +2‘ alors 1
    - Score = 1
    - Dénombré dans CONFORME
- Si i ‘ est supérieur à i +2’ et inférieur ou égal à 2i
    - Score = 0.65
    - Dénombré dans SEMI_CONFORME
- Si i’ est supérieur à 2i alors 0
    - Score = 0
    - Situation inacceptable faible frequence

Le barème de la régularité ne comporte pas de palier à 0 point hors situation inacceptable : la colonne NON_CONFORME,
qui dénombre les intervalles dont le score vaut exactement 0, vaut donc toujours 0 en pratique.

### Situation inacceptable de capacité d'emport

Une troisième typologie de situation inacceptable est prévue pour la régularité : le dépassement de la capacité
d'emport (`SITUATION_INACCEPTABLE_CAPACITE_D_EMPORT`). Son mode de calcul n'est pas encore arrêté, la colonne est donc
produite en sortie mais toujours valorisée à 0 : elle n'affecte ni le score de conformité, ni le total des situations
inacceptables tant que le calcul n'est pas implémenté.

### Comment les passages réels sont-ils associés aux passages théoriques à un arrêt ?

- Toutes les heures réelles sont considérées à l'exception de la première heure de la journée n'ayant pas de passage
antérieur donc pas d'interval. Ce premier passage reste compté dans NOMBRE_PASSAGES_REELS (il est forcé à
"conforme") mais est exclu de NOMBRE_MESURES_REELLES, qui compte des intervalles (et non des passages) : seuls les passages ayant effectivement
produit un intervalle mesuré y contribuent. Cette convention évite de pénaliser une ligne pour une limite de la donnée (absence de passage
antérieur), mais elle fait que ce premier passage rapporte malgré tout 1 point à SCORE_DE_CONFORMITE sans qu'aucun
intervalle n'ait réellement été mesuré ; NOMBRE_MESURES_REELLES n'est donc pas le dénominateur de TAUX_DE_CONFORMITE,
mais un indicateur du volume de données réellement disponible pour apprécier la régularité.
- On associe à chaque heure réelle l'heure théorique la plus proche. (Une même heure théorique peut être associée à
deux heures réelles différentes)
- Dans le cas ou une heure réelle est aussi aussi proche de l'heure théorique inferieur que de l'heure théorique
supérieur on prend l'heure associée maximisant le score et minimisant les situations inacceptables.

### Calcul du score pour une ligne par jours

Le score final est calculé de la manière suivante:
- Le nombre de situations inacceptables est la somme des situations inacceptables générées par trajets. Le total est la
somme des trois typologies : train de bus, écart important et capacité d'emport.
- Le score est égal à la somme des scores par arrêts divisée par la somme des passages théoriques par arrêts.
- Le nombre de passages conformes (hors premier passage de chaque arrêt), semi conformes et non conformes est
également remonté par ligne.

Lors de l'agrégation (par mois, période, année...), les nombres de courses, de passages, le nombre de mesures
réelles, le score de conformité, les nombres de passages conformes, semi conformes et non conformes ainsi que chaque typologie
de situation inacceptable sont sommés par ligne, puis le taux de conformité et le taux d'absence de données sont
recalculés à partir de ces totaux.
