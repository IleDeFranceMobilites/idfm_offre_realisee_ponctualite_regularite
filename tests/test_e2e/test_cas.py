"""Tests de bout en bout des règles métier : une entrée de `VERIFICATIONS` par cas.

    identifiant, regle : ce que le cas prouve, en une phrase
    given              : les passages de départ (ou {jour: passages})
    when               : le calcul lancé
    then               : ce qu'on doit lire dans le fichier produit
    sortie             : le fichier lu (ponctualité du jour par défaut)
    anomalie           : bug connu, `then` est le bon résultat mais le code ne le produit pas encore
    obtenu_actuel      : ce que produit le bug : le test échoue si le comportement change

Les chiffres sont dans les paramètres : un cas se lit « écart = seuil + 1 seconde », pas « 08:05:01 ».
"""
import sys
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import pytest

import offre_realisee

# =====================================================================================================================
# Paramètres : les seuils des règles
# =====================================================================================================================
SECONDE = timedelta(seconds=1)
MINUTE = timedelta(minutes=1)
A_L_HEURE = timedelta()

# Haute fréquence : moins d'une heure entre un passage et le 5e suivant
FENETRE_HAUTE_FREQUENCE = 60 * MINUTE
RANG_PASSAGE_SUIVANT = 5

AVANCE_INACCEPTABLE = 1 * MINUTE  # sauf au terminus
LIMITE_AFFECTATION = 60 * MINUTE  # au-delà, en avance ou en retard, le passage réel n'est pas affecté


# Intervalle entre passages à partir duquel l'arrêt n'est plus en haute fréquence
INTERVALLE_BASSE_FREQUENCE = FENETRE_HAUTE_FREQUENCE / RANG_PASSAGE_SUIVANT
INTERVALLES_BASSE_FREQUENCE = [15 * MINUTE, 30 * MINUTE]
INTERVALLES_HAUTE_FREQUENCE = [5 * MINUTE, 10 * MINUTE]

# Ponctualité : retard maximal pour 1 point, retard maximal semi-conforme, retard inacceptable
SEUIL_CONFORME_BASSE_FREQUENCE = 5 * MINUTE
SEUIL_SEMI_CONFORME_BASSE_FREQUENCE = 10 * MINUTE
RETARD_INACCEPTABLE_BASSE_FREQUENCE = 15 * MINUTE
SEUIL_CONFORME_HAUTE_FREQUENCE = 3 * MINUTE
SEUIL_SEMI_CONFORME_HAUTE_FREQUENCE = 6 * MINUTE
RETARD_INACCEPTABLE_HAUTE_FREQUENCE = 12 * MINUTE

# Régularité
INTERVALLE_TRAIN_DE_BUS = 90 * SECONDE  # intervalle réel en dessous duquel les bus forment un train
DEPASSEMENT_REGULIER = 2 * MINUTE  # dépassement toléré de l'intervalle prévu
FACTEUR_ECART_IMPORTANT = 2  # intervalle réel au-delà de 2 fois le prévu
POINTS_SEMI_REGULIER = 0.65

# =====================================================================================================================
# Given : les données de départ
# =====================================================================================================================
DEBUT_SERVICE = '08:00'
JOUR = '2023-09-27'  # mercredi, plein trafic


class Passage(NamedTuple):
    """Un passage à un arrêt. Les heures sont des durées depuis DEBUT_SERVICE."""
    prevu: timedelta = A_L_HEURE  # None : passage non prévu, `ecart` compte alors depuis le début du service
    ecart: timedelta = A_L_HEURE  # réel - prévu ; None : pas de passage réel
    course: str = 'C1'
    arret: str = 'X'
    ligne: str = 'L1'
    sens: str = 'A'
    terminus: bool = False

    @property
    def reel(self):
        return None if self.ecart is None else (self.prevu or A_L_HEURE) + self.ecart


class PassageBrut(NamedTuple):
    """Un passage tel que livré par le transporteur, avant préparation."""
    depart_prevu: timedelta = None
    arrivee_prevue: timedelta = None
    depart_reel: timedelta = None
    arrivee_reelle: timedelta = None
    evaluable: bool = True
    course: str = 'C1'
    terminus: bool = False


def arret(intervalle, ecarts, premier_intervalle=None, terminus=False):
    """Les passages d'un arrêt, prévus tous les `intervalle`, un par écart.

    Le deuxième passage peut être éloigné du premier avec `premier_intervalle`.
    """
    premier_intervalle = premier_intervalle or intervalle
    prevus = [A_L_HEURE] + [premier_intervalle + rang * intervalle for rang in range(len(ecarts) - 1)]
    return [Passage(prevu, ecart, course=f'C{rang}', terminus=terminus)
            for rang, (prevu, ecart) in enumerate(zip(prevus, ecarts))]


UN_PASSAGE = [Passage()]
ARRET_REGULIER = arret(10 * MINUTE, [A_L_HEURE] * (RANG_PASSAGE_SUIVANT + 1))  # haute fréquence, tout à l'heure

# =====================================================================================================================
# When : le calcul lancé (options de la commande `offre_realisee`)
# =====================================================================================================================
CALCUL_PONCTUALITE = ['--no-regularite', '--no-aggregation']
CALCUL_REGULARITE = ['--no-ponctualite', '--no-aggregation']
PERIODE_ETE = ['--periode-ete-start-date=2023-07-01', '--periode-ete-end-date=2023-08-31']
CALCUL_ET_AGREGATION = ['--no-regularite', *PERIODE_ETE]
PREPARATION_PUIS_PONCTUALITE = ['--preparation', *CALCUL_PONCTUALITE]

# =====================================================================================================================
# Then : ce qu'on lit dans le fichier produit
# =====================================================================================================================
FICHIER_PONCTUALITE = 'ponctualite/mesure_ponctualite_2023_09_27.csv'
FICHIER_ERREUR = 'ponctualite/mesure_ponctualite__2023_09_27_error.csv'
FICHIER_REGULARITE = 'regularite/mesure_regularite_2023_09_27.csv'
FICHIER_PERIODE = 'by_period/ponctualite/mesure_ponctualite_2023_plein_trafic.csv'
AUCUN_FICHIER = None
TOUS_LES_FICHIERS = 'tous'  # `then` est alors la liste des fichiers CSV produits

SITUATION_AVANCE = 'SITUATION_INACCEPTABLE_AVANCE'
SITUATION_RETARD = 'SITUATION_INACCEPTABLE_RETARD'
SITUATION_ABSENCE = 'SITUATION_INACCEPTABLE_THEORIQUE_SANS_HORAIRE_REEL_ATTRIBUE'


# =====================================================================================================================
# Un arrêt observé : 6 passages, le premier avec l'écart étudié, les 5 autres à l'heure (1 point chacun)
# =====================================================================================================================
AUTRES_A_L_HEURE = [A_L_HEURE] * RANG_PASSAGE_SUIVANT
AUTRES = len(AUTRES_A_L_HEURE)  # leurs points


def observe(ecart, intervalle, terminus=False):
    # Le deuxième passage est repoussé après le passage observé, pour ne vérifier qu'une règle à la fois
    return arret(intervalle, [ecart, *AUTRES_A_L_HEURE], max(intervalle, ecart + MINUTE), terminus)


# =====================================================================================================================
# Journée complète : une course par sens. Les retards ordinaires restent sous le seuil inacceptable.
# =====================================================================================================================
INTERVALLE_COURSE = 3 * MINUTE
ORDINAIRE = 2 * MINUTE
TRES_EN_RETARD = RETARD_INACCEPTABLE_BASSE_FREQUENCE + MINUTE

ARRETS_ALLER = [f'S{rang:02d}' for rang in range(1, 19)]
DESSERVI_AU_RETOUR_SEULEMENT = 'S07'
JAMAIS_DESSERVI = 'S11'
TRES_EN_RETARD_A_L_ALLER = ['S14', 'S15']
ECARTS_ALLER = {
    **dict.fromkeys(ARRETS_ALLER, ORDINAIRE),
    **dict.fromkeys([DESSERVI_AU_RETOUR_SEULEMENT, JAMAIS_DESSERVI], None),
    **dict.fromkeys(TRES_EN_RETARD_A_L_ALLER, TRES_EN_RETARD),
}

# Retour : les premiers arrêts au-delà de la limite d'affectation, puis tous les autres horodatés au même instant
AU_DELA_DE_LA_LIMITE = ['R01', 'R02']
HORODATES_AU_MEME_INSTANT = [
    'R03', 'S15', 'R05', 'R06', 'S09', 'R08', DESSERVI_AU_RETOUR_SEULEMENT, 'R10', 'R11', 'S04', 'R13', 'R14', 'S01']
ARRETS_RETOUR = AU_DELA_DE_LA_LIMITE + HORODATES_AU_MEME_INSTANT
DEPART_RETOUR = 60 * MINUTE
INSTANT = DEPART_RETOUR + 2 * INTERVALLE_COURSE + LIMITE_AFFECTATION - MINUTE

COURSE_ALLER = [
    Passage(rang * INTERVALLE_COURSE, ECARTS_ALLER[nom], course='ALLER', arret=nom, sens=0,
            terminus=nom == ARRETS_ALLER[-1])
    for rang, nom in enumerate(ARRETS_ALLER)]
COURSE_RETOUR = [
    Passage(prevu, LIMITE_AFFECTATION + MINUTE if nom in AU_DELA_DE_LA_LIMITE else INSTANT - prevu,
            course='RETOUR', arret=nom, sens=1, terminus=nom == ARRETS_RETOUR[-1])
    for rang, nom in enumerate(ARRETS_RETOUR)
    for prevu in [DEPART_RETOUR + rang * INTERVALLE_COURSE]]

# Totaux attendus : l'arrêt jamais desservi est retiré ; manquent ensuite un passage à l'aller et ceux au-delà
PASSAGES_THEORIQUES = len(ARRETS_ALLER) + len(ARRETS_RETOUR) - 1
PASSAGES_REELS = PASSAGES_THEORIQUES - 1 - len(AU_DELA_DE_LA_LIMITE)

# =====================================================================================================================
# Les vérifications
# =====================================================================================================================
VERIFICATIONS = [
    # --- Ponctualité, basse fréquence ------------------------------------------------------------
    *[{**cas, 'identifiant': f"{cas['identifiant']}[{intervalle // MINUTE}min]"}
      for intervalle in INTERVALLES_BASSE_FREQUENCE
      for cas in [
        dict(
            identifiant='BASSE-FREQUENCE-01',
            regle="une avance d'une minute est inacceptable",
            given=observe(-AVANCE_INACCEPTABLE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-02',
            regle="une avance de moins d'une minute est conforme",
            given=observe(-AVANCE_INACCEPTABLE + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'AVANCE_CONFORME': AUTRES + 1, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='BASSE-FREQUENCE-03',
            regle="un passage à l'heure est conforme",
            given=observe(A_L_HEURE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'AVANCE_CONFORME': AUTRES + 1, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='BASSE-FREQUENCE-04',
            regle="un retard jusqu'au seuil conforme vaut 1 point",
            given=observe(SEUIL_CONFORME_BASSE_FREQUENCE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='BASSE-FREQUENCE-05',
            regle='au-delà du seuil conforme, le passage est semi-conforme',
            given=observe(SEUIL_CONFORME_BASSE_FREQUENCE + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_50_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 0.5}]),
        dict(
            identifiant='BASSE-FREQUENCE-06',
            regle="il le reste jusqu'au seuil semi-conforme",
            given=observe(SEUIL_SEMI_CONFORME_BASSE_FREQUENCE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_50_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 0.5}]),
        dict(
            identifiant='BASSE-FREQUENCE-07',
            regle='au-delà du seuil semi-conforme, le passage perd encore des points',
            given=observe(SEUIL_SEMI_CONFORME_BASSE_FREQUENCE + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_NON_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-08',
            regle="à 1 s du retard inacceptable, pas encore de situation inacceptable",
            given=observe(RETARD_INACCEPTABLE_BASSE_FREQUENCE - SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_NON_CONFORME': 1, SITUATION_RETARD: 0, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-09',
            regle='le retard inacceptable est une situation inacceptable',
            given=observe(RETARD_INACCEPTABLE_BASSE_FREQUENCE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_RETARD: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-10',
            regle='au terminus, une avance est toujours conforme',
            given=observe(-2 * RETARD_INACCEPTABLE_BASSE_FREQUENCE, intervalle, terminus=True),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 0, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='BASSE-FREQUENCE-11',
            regle='au terminus, le retard reste inacceptable',
            given=observe(RETARD_INACCEPTABLE_BASSE_FREQUENCE, intervalle, terminus=True),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_RETARD: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-AVANCE',
            regle="le premier passage d'un arrêt, très en avance, lui est affecté",
            given=observe(-intervalle - SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-12',
            regle="à la limite d'affectation en retard, le passage réel est encore affecté",
            given=observe(LIMITE_AFFECTATION, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_RETARD: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-13',
            regle="au-delà de la limite en retard, le passage réel n'est pas affecté",
            given=observe(LIMITE_AFFECTATION + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_ABSENCE: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-14',
            regle="au-delà de la limite en avance, le passage réel n'est pas affecté",
            given=observe(-LIMITE_AFFECTATION - SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_ABSENCE: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='BASSE-FREQUENCE-15',
            regle="à la limite d'affectation en avance, le passage réel est encore affecté",
            given=observe(-LIMITE_AFFECTATION, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 1, SITUATION_ABSENCE: 0, 'SCORE_DE_CONFORMITE': AUTRES}]),
      ]],

    # --- Ponctualité, haute fréquence ------------------------------------------------------------
    *[{**cas, 'identifiant': f"{cas['identifiant']}[{intervalle // MINUTE}min]"}
      for intervalle in INTERVALLES_HAUTE_FREQUENCE
      for cas in [
        dict(
            identifiant='HAUTE-FREQUENCE-01',
            regle="une avance d'une minute est inacceptable",
            given=observe(-AVANCE_INACCEPTABLE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='HAUTE-FREQUENCE-02',
            regle="une avance de moins d'une minute est conforme",
            given=observe(-AVANCE_INACCEPTABLE + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'AVANCE_CONFORME': AUTRES + 1, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='HAUTE-FREQUENCE-03',
            regle="un passage à l'heure est conforme",
            given=observe(A_L_HEURE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'AVANCE_CONFORME': AUTRES + 1, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='HAUTE-FREQUENCE-04',
            regle="un retard jusqu'au seuil conforme vaut 1 point",
            given=observe(SEUIL_CONFORME_HAUTE_FREQUENCE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='HAUTE-FREQUENCE-05',
            regle='au-delà du seuil conforme, le passage est semi-conforme',
            given=observe(SEUIL_CONFORME_HAUTE_FREQUENCE + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_75_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 0.75}]),
        dict(
            identifiant='HAUTE-FREQUENCE-06',
            regle="il le reste jusqu'au seuil semi-conforme",
            given=observe(SEUIL_SEMI_CONFORME_HAUTE_FREQUENCE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_75_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 0.75}]),
        dict(
            identifiant='HAUTE-FREQUENCE-07',
            regle='au-delà du seuil semi-conforme, le passage perd encore des points',
            given=observe(SEUIL_SEMI_CONFORME_HAUTE_FREQUENCE + SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_25_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + 0.25}]),
        dict(
            identifiant='HAUTE-FREQUENCE-08',
            regle="à 1 s du retard inacceptable, pas encore de situation inacceptable",
            given=observe(RETARD_INACCEPTABLE_HAUTE_FREQUENCE - SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{'RETARD_25_CONFORME': 1, SITUATION_RETARD: 0, 'SCORE_DE_CONFORMITE': AUTRES + 0.25}]),
        dict(
            identifiant='HAUTE-FREQUENCE-09',
            regle='le retard inacceptable est une situation inacceptable',
            given=observe(RETARD_INACCEPTABLE_HAUTE_FREQUENCE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_RETARD: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='HAUTE-FREQUENCE-10',
            regle='au terminus, une avance est toujours conforme',
            given=observe(-2 * RETARD_INACCEPTABLE_HAUTE_FREQUENCE, intervalle, terminus=True),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 0, 'SCORE_DE_CONFORMITE': AUTRES + 1}]),
        dict(
            identifiant='HAUTE-FREQUENCE-11',
            regle='au terminus, le retard reste inacceptable',
            given=observe(RETARD_INACCEPTABLE_HAUTE_FREQUENCE, intervalle, terminus=True),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_RETARD: 1, 'SCORE_DE_CONFORMITE': AUTRES}]),
        dict(
            identifiant='HAUTE-FREQUENCE-AVANCE',
            regle="le premier passage d'un arrêt, très en avance, lui est affecté",
            given=observe(-intervalle - SECONDE, intervalle),
            when=CALCUL_PONCTUALITE,
            then=[{SITUATION_AVANCE: 1, 'SCORE_DE_CONFORMITE': AUTRES}],
            anomalie="l'intervalle précédent ne tient compte que des passages de même fréquence",
            # Le passage de 08:00 prend l'heure du suivant, en retard d'un intervalle : 0,75 ou 0,25 point
            obtenu_actuel=[{SITUATION_AVANCE: 1,
                            'SCORE_DE_CONFORMITE': AUTRES - (0.25 if intervalle == 5 * MINUTE else 0.75)}]),
      ]],

    # --- Frontière entre haute et basse fréquence----------------------------------------------------------------------
    dict(
        identifiant='FREQUENCE-01',
        regle="moins d'une heure jusqu'au 5e passage suivant : haute fréquence",
        given=observe(SEUIL_CONFORME_HAUTE_FREQUENCE + SECONDE, INTERVALLE_BASSE_FREQUENCE - SECONDE),
        when=CALCUL_PONCTUALITE,
        then=[{'RETARD_75_CONFORME': 1, 'RETARD_CONFORME': 0}]),
    dict(
        identifiant='FREQUENCE-02',
        regle="une heure pile jusqu'au 5e passage suivant : basse fréquence",
        given=observe(SEUIL_CONFORME_HAUTE_FREQUENCE + SECONDE, INTERVALLE_BASSE_FREQUENCE),
        when=CALCUL_PONCTUALITE,
        then=[{'RETARD_75_CONFORME': 0, 'RETARD_CONFORME': 1}]),

    # --- Affectation des heures réelles ------------------------------------------------------------------------------
    dict(
        identifiant='AFFECTATION-01',
        regle="sans heure réelle, le passage est une situation inacceptable d'absence",
        given=[Passage(ecart=None)],
        when=CALCUL_PONCTUALITE,
        then=[{SITUATION_ABSENCE: 1, 'TAUX_ABSENCE_DE_DONNEES': 100}]),
    *[dict(
        identifiant=f'AFFECTATION-02[{intervalle // MINUTE}min]',
        regle='un bus qui dépasse le passage suivant est affecté à celui-ci',
        given=arret(intervalle, [intervalle + SECONDE, None, *AUTRES_A_L_HEURE[1:]]),
        when=CALCUL_PONCTUALITE,
        then=[{'RETARD_CONFORME': 1, SITUATION_RETARD: 0, SITUATION_ABSENCE: 1}])
      for intervalle in INTERVALLES_BASSE_FREQUENCE + INTERVALLES_HAUTE_FREQUENCE],
    dict(
        identifiant='AFFECTATION-03',
        regle="éviter une situation inacceptable prime sur l'obtention d'un meilleur score",
        # Le 1er bus passe 30 s avant le 2e horaire : l'y affecter donnerait 1 point au lieu de 2 x 0,5,
        # mais laisserait le 1er horaire sans bus
        given=arret(10 * MINUTE, [10 * MINUTE - 30 * SECONDE, 8 * MINUTE]),
        when=CALCUL_PONCTUALITE,
        then=[{'RETARD_50_CONFORME': 2, SITUATION_ABSENCE: 0, 'SCORE_DE_CONFORMITE': 1}]),
    dict(
        identifiant='AFFECTATION-04',
        regle="un passage réel non prévu n'est pas compté",
        given=[*UN_PASSAGE, Passage(prevu=None, ecart=30 * MINUTE, course='C9')],
        when=CALCUL_PONCTUALITE,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 1, 'NOMBRE_PASSAGES_REELS': 1, 'NOMBRE_COURSES_THEORIQUES': 1}]),

    # --- Situations inacceptables et totaux d'une ligne --------------------------------------------------------------
    dict(
        identifiant='LIGNE-01',
        regle='les retards inacceptables comptent pour une seule situation par course',
        given=[Passage(ecart=TRES_EN_RETARD, arret='X'),
               Passage(prevu=5 * MINUTE, ecart=TRES_EN_RETARD, arret='Y')],
        when=CALCUL_PONCTUALITE,
        then=[{SITUATION_RETARD: 1, 'SITUATION_INACCEPTABLE_TOTAL': 1}]),
    dict(
        identifiant='LIGNE-02',
        regle='les absences comptent pour une seule situation par course',
        given=[Passage(ecart=None, arret='X'),
               Passage(prevu=5 * MINUTE, ecart=None, arret='Y'),
               Passage(prevu=60 * MINUTE, course='C2', arret='X'),
               Passage(prevu=65 * MINUTE, course='C2', arret='Y')],
        when=CALCUL_PONCTUALITE,
        then=[{SITUATION_ABSENCE: 1, 'NON_PASSAGE_ARRET': 2}]),
    dict(
        identifiant='LIGNE-03',
        regle='les avances inacceptables comptent une situation par arrêt',
        given=[Passage(ecart=-5 * MINUTE, arret='X'),
               Passage(prevu=5 * MINUTE, ecart=-5 * MINUTE, arret='Y')],
        when=CALCUL_PONCTUALITE,
        then=[{SITUATION_AVANCE: 2}]),
    dict(
        identifiant='LIGNE-04',
        regle='chaque ligne est calculée séparément, et le fichier est trié par ligne',
        given=[Passage(ecart=None, course='C2', ligne='L2'), *UN_PASSAGE],
        when=CALCUL_PONCTUALITE,
        then=[{'LIGNE': 'L1', 'TAUX_DE_CONFORMITE': 100}, {'LIGNE': 'L2', 'TAUX_DE_CONFORMITE': 0}]),

    # --- Nettoyage des données ---------------------------------------------------------------------------------------
    dict(
        identifiant='NETTOYAGE-01',
        regle='un passage en double est compté une fois',
        given=[Passage(), Passage()],
        when=CALCUL_PONCTUALITE,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 1}]),
    dict(
        identifiant='NETTOYAGE-02',
        regle='entre deux heures réelles pour une même heure prévue, la plus tôt est retenue',
        given=[Passage(), Passage(ecart=7 * MINUTE)],
        when=CALCUL_PONCTUALITE,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 1, 'SCORE_DE_CONFORMITE': 1}]),
    dict(
        identifiant='NETTOYAGE-03',
        regle='un arrêt jamais desservi de la journée est ignoré',
        given=[*UN_PASSAGE, Passage(prevu=5 * MINUTE, ecart=None, arret='Y')],
        when=CALCUL_PONCTUALITE,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 1}]),
    dict(
        identifiant='NETTOYAGE-04',
        regle="un arrêt desservi dans l'autre sens seulement reste compté : absence",
        given=[Passage(ecart=None), Passage(prevu=60 * MINUTE, course='C2', sens='R')],
        when=CALCUL_PONCTUALITE,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 2, SITUATION_ABSENCE: 1}]),
    dict(
        identifiant='NETTOYAGE-05',
        regle='un arrêt desservi par une autre ligne seulement reste compté : absence',
        given=[Passage(ecart=None), Passage(prevu=60 * MINUTE, course='C2', ligne='L2')],
        when=CALCUL_PONCTUALITE,
        then=[{'LIGNE': 'L1', SITUATION_ABSENCE: 1}, {'LIGNE': 'L2', SITUATION_ABSENCE: 0}]),

    # --- Fichiers d'erreur -------------------------------------------------------------------------------------------
    dict(
        identifiant='ERREUR-01',
        regle="un sens non renseigné produit un fichier d'erreur",
        given=[Passage(sens=None)],
        when=CALCUL_PONCTUALITE,
        then=[{'ARRET': 'X'}], sortie=FICHIER_ERREUR,
        anomalie="l'écriture du fichier d'erreur lève KeyError",
        obtenu_actuel=KeyError),
    dict(
        identifiant='ERREUR-02',
        regle="des données sans aucune heure prévue produisent un fichier d'erreur",
        given=[Passage(prevu=None)],
        when=CALCUL_PONCTUALITE,
        then=[{'ARRET': 'X'}], sortie=FICHIER_ERREUR,
        anomalie="l'écriture du fichier d'erreur lève KeyError",
        obtenu_actuel=KeyError),
    dict(
        identifiant='ERREUR-03',
        regle="un arrêt non renseigné produit un fichier d'erreur",
        given=[*UN_PASSAGE, Passage(prevu=60 * MINUTE, arret=None)],
        when=CALCUL_PONCTUALITE,
        then=[{'ARRET': 'X'}, {'ARRET': None}], sortie=FICHIER_ERREUR,
        anomalie='les passages sans ARRET sont supprimés en silence',
        obtenu_actuel=AUCUN_FICHIER),

    # --- Régularité --------------------------------------------------------------------------------------------------
    dict(
        identifiant='REGULARITE-01',
        regle="la régularité n'est calculée qu'en haute fréquence",
        given=UN_PASSAGE,
        when=CALCUL_REGULARITE,
        then=[], sortie=TOUS_LES_FICHIERS),
    *[{**cas, 'identifiant': f"{cas['identifiant']}[{intervalle // MINUTE}min]"}
      for intervalle in INTERVALLES_HAUTE_FREQUENCE
      for cas in [
        dict(
            identifiant='REGULARITE-02',
            regle='des intervalles tenus sont conformes',
            given=arret(intervalle, [A_L_HEURE, *AUTRES_A_L_HEURE]),
            when=CALCUL_REGULARITE,
            then=[{'CONFORME': AUTRES, 'NOMBRE_MESURES_REELLES': AUTRES, 'TAUX_DE_CONFORMITE': 100}],
            sortie=FICHIER_REGULARITE),
        dict(
            identifiant='REGULARITE-03',
            regle='deux bus trop rapprochés forment un train de bus',
            given=arret(intervalle, [A_L_HEURE, INTERVALLE_TRAIN_DE_BUS - SECONDE - intervalle, *AUTRES_A_L_HEURE[1:]]),
            when=CALCUL_REGULARITE,
            then=[{'SITUATION_INACCEPTABLE_TRAIN_DE_BUS': 1}],
            sortie=FICHIER_REGULARITE),
        dict(
            identifiant='REGULARITE-04',
            regle='un intervalle dépassé dans la tolérance reste conforme',
            given=arret(intervalle, [*AUTRES_A_L_HEURE, DEPASSEMENT_REGULIER]),
            when=CALCUL_REGULARITE,
            then=[{'CONFORME': AUTRES, 'SEMI_CONFORME': 0}],
            sortie=FICHIER_REGULARITE),
        dict(
            identifiant='REGULARITE-05',
            regle='au-delà de la tolérance, il est semi-conforme',
            given=arret(intervalle, [*AUTRES_A_L_HEURE, DEPASSEMENT_REGULIER + SECONDE]),
            when=CALCUL_REGULARITE,
            then=[{'CONFORME': AUTRES - 1, 'SEMI_CONFORME': 1, 'SCORE_DE_CONFORMITE': AUTRES + POINTS_SEMI_REGULIER}],
            sortie=FICHIER_REGULARITE),
        dict(
            identifiant='REGULARITE-06',
            regle="au-delà du facteur d'écart, l'intervalle est inacceptable",
            given=arret(intervalle, [*AUTRES_A_L_HEURE, (FACTEUR_ECART_IMPORTANT - 1) * intervalle + SECONDE]),
            when=CALCUL_REGULARITE,
            then=[{'SITUATION_INACCEPTABLE_ECART_IMPORTANT': 1}],
            sortie=FICHIER_REGULARITE),
        dict(
            identifiant='REGULARITE-07',
            regle="à l'intervalle de train de bus pile, pas de train de bus",
            given=arret(intervalle, [A_L_HEURE, INTERVALLE_TRAIN_DE_BUS - intervalle, *AUTRES_A_L_HEURE[1:]]),
            when=CALCUL_REGULARITE,
            then=[{'SITUATION_INACCEPTABLE_TRAIN_DE_BUS': 0}],
            sortie=FICHIER_REGULARITE),
        dict(
            identifiant='REGULARITE-08',
            regle="au facteur d'écart pile, l'intervalle n'est pas encore inacceptable",
            given=arret(intervalle, [*AUTRES_A_L_HEURE, (FACTEUR_ECART_IMPORTANT - 1) * intervalle]),
            when=CALCUL_REGULARITE,
            then=[{'SITUATION_INACCEPTABLE_ECART_IMPORTANT': 0, 'SEMI_CONFORME': 1}],
            sortie=FICHIER_REGULARITE),
      ]],

    # --- Préparation des données transporteur ------------------------------------------------------------------------
    dict(
        identifiant='PREPARATION-01',
        regle="l'heure de départ est prioritaire sur l'heure d'arrivée",
        given=[PassageBrut(depart_prevu=A_L_HEURE, arrivee_prevue=-10 * MINUTE,
                           depart_reel=A_L_HEURE, arrivee_reelle=-10 * MINUTE)],
        when=PREPARATION_PUIS_PONCTUALITE,
        then=[{'AVANCE_CONFORME': 1}]),
    dict(
        identifiant='PREPARATION-02',
        regle="sans heure de départ, l'heure d'arrivée est utilisée",
        given=[PassageBrut(arrivee_prevue=A_L_HEURE, arrivee_reelle=4 * MINUTE, terminus=True)],
        when=PREPARATION_PUIS_PONCTUALITE,
        then=[{'RETARD_CONFORME': 1}]),
    dict(
        identifiant='PREPARATION-03',
        regle='un passage non évaluable est écarté',
        given=[PassageBrut(depart_prevu=A_L_HEURE, depart_reel=A_L_HEURE),
               PassageBrut(depart_prevu=60 * MINUTE, evaluable=False, course='C2')],
        when=PREPARATION_PUIS_PONCTUALITE,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 1}]),
    dict(
        identifiant='PREPARATION-04',
        regle="l'évaluabilité doit être un booléen, pas un texte",
        given=[PassageBrut(depart_prevu=A_L_HEURE, depart_reel=A_L_HEURE, evaluable='false')],
        when=PREPARATION_PUIS_PONCTUALITE,
        then=ValueError),

    # --- Agrégation --------------------------------------------------------------------------------------------------
    dict(
        identifiant='AGREGATION-01',
        regle='les jours sont additionnés et les taux recalculés',
        given={JOUR: UN_PASSAGE, '2023-09-28': [Passage(ecart=None)]},
        when=CALCUL_ET_AGREGATION,
        then=[{'LIGNE': 'L1', 'NOMBRE_PASSAGES_THEORIQUES': 2, 'TAUX_DE_CONFORMITE': 50}],
        sortie=FICHIER_PERIODE),
    dict(
        identifiant='AGREGATION-02',
        regle='une journée exceptionnelle est exclue',
        given={JOUR: UN_PASSAGE, '2023-09-28': UN_PASSAGE},
        when=[*CALCUL_ET_AGREGATION, '--list-journees-exceptionnelles', '2023-09-28'],
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 1}], sortie=FICHIER_PERIODE),
    dict(
        identifiant='AGREGATION-03',
        regle='un samedi de vacances est classé comme tel',
        given={'2023-10-21': UN_PASSAGE},
        when=CALCUL_ET_AGREGATION,
        then=[{'LIGNE': 'L1'}],
        sortie='by_period_weekdays/ponctualite/mesure_ponctualite_2023_saturday_vacances_scolaires.csv'),
    dict(
        identifiant='AGREGATION-04',
        regle='un jour férié est classé avec les dimanches',
        given={'2023-11-01': UN_PASSAGE},
        when=CALCUL_ET_AGREGATION,
        then=[{'LIGNE': 'L1'}],
        sortie='by_period_weekdays/ponctualite/mesure_ponctualite_2023_sunday_or_holiday_vacances_scolaires.csv'),
    dict(
        identifiant='AGREGATION-05',
        regle="un jour d'été est classé dans la période d'été",
        given={'2023-07-05': UN_PASSAGE},
        when=CALCUL_ET_AGREGATION,
        then=[{'LIGNE': 'L1'}], sortie='by_period/ponctualite/mesure_ponctualite_2023_ete.csv'),
    dict(
        identifiant='AGREGATION-06',
        regle='un jour sans données dans la plage est ignoré',
        given={JOUR: UN_PASSAGE, '2023-09-29': UN_PASSAGE},
        when=CALCUL_ET_AGREGATION,
        then=[{'NOMBRE_PASSAGES_THEORIQUES': 2}], sortie=FICHIER_PERIODE,
        anomalie="un jour sans données plante le calcul journalier (KeyError sur le fichier d'erreur)",
        obtenu_actuel=KeyError),
    dict(
        identifiant='AGREGATION-07',
        regle='la ligne « 1 » reste une seule ligne',
        given={JOUR: [Passage(ligne='1')],
               '2023-09-28': [Passage(ligne='1'), Passage(ligne='T1', course='C2')]},
        when=CALCUL_ET_AGREGATION,
        then=[{'LIGNE': '1', 'NOMBRE_PASSAGES_THEORIQUES': 2}, {'LIGNE': 'T1', 'NOMBRE_PASSAGES_THEORIQUES': 1}],
        sortie=FICHIER_PERIODE,
        anomalie='LIGNE relue en nombre ou en texte selon le jour',
        obtenu_actuel=[{'LIGNE': '1', 'NOMBRE_PASSAGES_THEORIQUES': 1}, {'LIGNE': '1', 'NOMBRE_PASSAGES_THEORIQUES': 1},
                       {'LIGNE': 'T1', 'NOMBRE_PASSAGES_THEORIQUES': 1}]),
    dict(
        identifiant='AGREGATION-08',
        regle='en régularité, un jour sans haute fréquence est ignoré',
        given={JOUR: ARRET_REGULIER, '2023-09-28': UN_PASSAGE},
        when=['--no-ponctualite', *PERIODE_ETE],
        then=[{'LIGNE': 'L1', 'NOMBRE_PASSAGES_THEORIQUES': 6}],
        sortie='by_period/regularite/mesure_regularite_2023_plein_trafic.csv',
        anomalie="un jour sans fichier de mesure arrête l'agrégation",
        obtenu_actuel=FileNotFoundError),

    # --- Options de la commande --------------------------------------------------------------------------------------
    dict(
        identifiant='OPTION-01',
        regle='le résultat ne dépend pas du nombre de processus',
        given=[Passage(ecart=None, course='C2', ligne='L2'), *UN_PASSAGE],
        when=[*CALCUL_PONCTUALITE, '--n-thread=2'],
        then=[{'LIGNE': 'L1', 'NOMBRE_PASSAGES_THEORIQUES': 1, 'SCORE_DE_CONFORMITE': 1, SITUATION_ABSENCE: 0},
              {'LIGNE': 'L2', 'NOMBRE_PASSAGES_THEORIQUES': 1, 'SCORE_DE_CONFORMITE': 0, SITUATION_ABSENCE: 1}]),
    dict(
        identifiant='OPTION-02',
        regle='--no-ponctualite ne produit pas de fichier de ponctualité',
        given=ARRET_REGULIER,
        when=CALCUL_REGULARITE,
        then=[FICHIER_REGULARITE], sortie=TOUS_LES_FICHIERS),
    dict(
        identifiant='OPTION-03',
        regle='--no-mesure ne calcule rien',
        given=UN_PASSAGE,
        when=['--no-mesure', '--no-aggregation'],
        then=[], sortie=TOUS_LES_FICHIERS),
    dict(
        identifiant='OPTION-04',
        regle="l'agrégation fonctionne sans période d'été précisée",
        given=UN_PASSAGE,
        when=['--no-regularite'],
        then=[{'LIGNE': 'L1'}], sortie=FICHIER_PERIODE,
        anomalie="pas de période d'été par défaut : l'agrégation plante",
        obtenu_actuel=TypeError),

    # --- Journée complète --------------------------------------------------------------------------------------------
    dict(
        identifiant='JOURNEE-01',
        regle="deux courses : 2 situations inacceptables de retard et 2 d'absence",
        given=[*COURSE_ALLER, *COURSE_RETOUR],
        when=CALCUL_PONCTUALITE,
        then=[{'NOMBRE_COURSES_THEORIQUES': 2, 'NOMBRE_PASSAGES_THEORIQUES': PASSAGES_THEORIQUES,
               'NOMBRE_PASSAGES_REELS': PASSAGES_REELS,
               SITUATION_AVANCE: 0, SITUATION_RETARD: 2, SITUATION_ABSENCE: 2, 'SITUATION_INACCEPTABLE_TOTAL': 4,
               'TAUX_DE_SITUATION_INNACEPTABLE': round(4 / PASSAGES_THEORIQUES * 100, 2)}]),
]


# =====================================================================================================================
# Exécution d'une vérification
# =====================================================================================================================
def ecrit_donnees(dossier, jour, passages):
    """Écrit les passages d'un jour au format lu par la commande (brut ou préparé)."""
    debut = pd.Timestamp(f'{jour} {DEBUT_SERVICE}')

    def heures(durees):
        return [None if duree is None else debut + duree for duree in durees]

    if isinstance(passages[0], PassageBrut):
        donnees = pd.DataFrame({
            'LIGNE': 'L1', 'SENS_ID': 0, 'ARRET': 'X',
            'COURSE_ID': [passage.course for passage in passages],
            'IS_TERMINUS': [passage.terminus for passage in passages],
            'HEURE_DEPART_THEORIQUE': pd.to_datetime(heures(passage.depart_prevu for passage in passages)),
            'HEURE_ARRIVEE_THEORIQUE': pd.to_datetime(heures(passage.arrivee_prevue for passage in passages)),
            'HEURE_DEPART_REELLE': pd.to_datetime(heures(passage.depart_reel for passage in passages)),
            'HEURE_ARRIVEE_REELLE': pd.to_datetime(heures(passage.arrivee_reelle for passage in passages)),
            'PASSAGE_EVALUABLE': [passage.evaluable for passage in passages],
            'JOUR': jour,
        })
        donnees.to_parquet(dossier / 'input_brute' / f'offre_realisee_brute_{jour}.parquet')
    else:
        donnees = pd.DataFrame({
            'LIGNE': [passage.ligne for passage in passages],
            'SENS': [passage.sens for passage in passages],
            'ARRET': [passage.arret for passage in passages],
            'COURSE_ID': [passage.course for passage in passages],
            'HEURE_THEORIQUE': pd.to_datetime(heures(passage.prevu for passage in passages), utc=True),
            'HEURE_REELLE': pd.to_datetime(heures(passage.reel for passage in passages), utc=True),
            'IS_TERMINUS': [passage.terminus for passage in passages],
            'JOUR': jour,
        })
        donnees.to_parquet(dossier / 'input' / 'offre_realisee.parquet', partition_cols=['JOUR'])


class BugConnu(AssertionError):
    pass


@pytest.mark.parametrize('verification', [
    pytest.param(verification, id=verification['identifiant'], marks=(
        [pytest.mark.xfail(reason=verification['anomalie'], raises=BugConnu, strict=True)]
        if verification.get('anomalie') else []))
    for verification in VERIFICATIONS
])
def test_regle(verification, tmp_path, monkeypatch):
    # Given : les passages et le calendrier scolaire sur disque
    (tmp_path / 'input').mkdir()
    (tmp_path / 'input_brute').mkdir()
    pd.DataFrame({'description': ['Vacances'], 'start_date': ['2023-10-20T22:00:00+00:00'],
                  'end_date': ['2023-11-05T23:00:00+00:00']}
                 ).to_parquet(tmp_path / 'input' / 'calendrier_scolaire.parquet')
    given, then = verification['given'], verification['then']
    jours = given if isinstance(given, dict) else {JOUR: given}
    for jour, passages in jours.items():
        ecrit_donnees(tmp_path, jour, passages)

    # When : la commande, comme en production
    monkeypatch.setattr(sys, 'argv', ['offre_realisee', f'--data-path={tmp_path}', f'--start-date={min(jours)}',
                                      f'--end-date={max(jours)}', *verification['when']])
    try:
        offre_realisee.main()
        nom_sortie = verification.get('sortie', FICHIER_PONCTUALITE)
        sortie = Path(tmp_path, 'output', nom_sortie)
        obtenu = AUCUN_FICHIER
        if nom_sortie == TOUS_LES_FICHIERS:
            obtenu = sorted(str(chemin.relative_to(tmp_path / 'output'))
                            for chemin in (tmp_path / 'output').rglob('*.csv'))
        elif sortie.exists():
            donnees = pd.read_csv(sortie, dtype={'LIGNE': str}).round(2)
            colonnes = list(then[0]) if isinstance(then, list) else donnees.columns
            obtenu = donnees[colonnes].astype(object).where(donnees[colonnes].notna(), None).to_dict('records')
    except Exception as erreur:
        obtenu = type(erreur)

    # Assert
    if obtenu != then and 'obtenu_actuel' in verification and obtenu == verification['obtenu_actuel']:
        raise BugConnu(verification['anomalie'])
    assert obtenu == then, (
        f"[{verification['identifiant']}] {verification['regle']}\n  attendu : {then}\n  obtenu  : {obtenu}")
