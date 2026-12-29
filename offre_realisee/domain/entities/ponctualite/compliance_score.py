from datetime import timedelta

import numpy as np
from numba import njit

from offre_realisee.config.offre_realisee_config import FrequenceType, ComplianceType, MesureType

_ThresholdType = dict[FrequenceType, timedelta]

_SCORE_ABSENCE = ComplianceType.situation_inacceptable_absence
_SCORE_AVANCE_SI = ComplianceType.situation_inacceptable_avance
_SCORE_RETARD_SI = ComplianceType.situation_inacceptable_retard
_SCORE_CONFORME_AVANCE = ComplianceType.compliant_advance
_SCORE_CONFORME_RETARD = ComplianceType.compliant_delay


class FrequencyThreshold:
    lower_si: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=-1).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=-1).total_seconds(),
    }
    compliance_avance: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=0).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=0).total_seconds(),
    }
    compliance_retard: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=5).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=3).total_seconds(),
    }
    semi_compliance: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=10).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=6).total_seconds(),
    }
    upper_si: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=15).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=12).total_seconds(),
    }
    late_train: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=60).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=60).total_seconds(),
    }
    early_train: _ThresholdType = {
        FrequenceType.basse_frequence: timedelta(minutes=-60).total_seconds(),
        FrequenceType.haute_frequence: timedelta(minutes=-60).total_seconds(),
    }


def score(freq: FrequenceType, matrix: np.ndarray, is_terminus: np.ndarray,
          next_theorique_interval: np.ndarray) -> np.ndarray:
    """Calcul des scores de conformité pour la ponctualité.

    Parameters
    ----------
    freq : FrequenceType
        La fréquence de notre ligne (HF: Haute Frequence, BF: Basse Frequence).
    matrix : ndarray
        Matrice d'entrée contenant les deltas de temps entre les valeurs réelles et théoriques.
    is_terminus : ndarray
        Tableau de booléen indiquant si un arrêt est un terminus d'arrivée ou non.
    next_theorique_interval : ndarray
        Tableau contenant les intervalles de temps avec le prochain passage théorique.

    Returns
    -------
    matrix_score : ndarray
        Matrice contenant les scores de conformité:
        - ComplianceType.compliant_delay (1).
        - ComplianceType.compliant_advance(0.9999999)
        - ComplianceType.semi_compliant (0.75 en haute frequence, 0.5 en basse frequence).
        - ComplianceType.not_compliant (0.25 en haute frequence, 0 en basse frequence).
        - ComplianceType.situation_inacceptable_retard (-1000000): En retard.
        - ComplianceType.situation_inacceptable_avance (-999900): En avance.
        - ComplianceType.situation_inacceptable_absence (-999000): Pas de données.
    """
    seuils = (
        FrequencyThreshold.lower_si[freq],
        FrequencyThreshold.compliance_avance[freq],
        FrequencyThreshold.compliance_retard[freq],
        FrequencyThreshold.semi_compliance[freq],
        FrequencyThreshold.upper_si[freq],
        FrequencyThreshold.late_train[freq],
        FrequencyThreshold.early_train[freq],
    )

    return _score_matrice(
        np.asarray(matrix, dtype=float),
        np.asarray(is_terminus, dtype=bool),
        np.asarray(next_theorique_interval, dtype=float).ravel(),
        seuils,
        ComplianceType.semi_compliant[MesureType.ponctualite][freq],
        ComplianceType.not_compliant[MesureType.ponctualite][freq],
    )


@njit(cache=True)
def _score_matrice(matrix, is_terminus, next_theorique_interval, seuils, score_semi_conforme, score_non_conforme):
    matrix_score = np.empty(matrix.shape)

    for i in range(matrix.shape[0]):
        # L'intervalle précédent de la première ligne est celui de la dernière (NaN), qui n'a pas de suivant
        intervalle_suivant = next_theorique_interval[i]
        intervalle_precedent = next_theorique_interval[i - 1]

        for j in range(matrix.shape[1]):
            matrix_score[i, j] = _score_passage(
                matrix[i, j], is_terminus[i], intervalle_suivant, intervalle_precedent, seuils,
                score_semi_conforme, score_non_conforme
            )

    return matrix_score


@njit(cache=True)
def _score_passage(ecart, is_terminus, intervalle_suivant, intervalle_precedent, seuils,
                   score_semi_conforme, score_non_conforme):
    lower_si, compliance_avance, compliance_retard, semi_compliance, upper_si, late_train, early_train = seuils

    # Les heures réelles manquantes (NaN) sont des non assignments
    if np.isnan(ecart):
        return _SCORE_ABSENCE

    # Exception - bus en avance au terminus : il est compliant
    if is_terminus and ecart <= lower_si:
        return _SCORE_CONFORME_AVANCE

    # Un passage à plus d'une heure de retard ou d'avance, ou qui dépasse le passage théorique suivant (ou précédent),
    # n'est pas assigné
    if (ecart > late_train or ecart < early_train
            or ecart > intervalle_suivant or ecart < -intervalle_precedent):
        return _SCORE_ABSENCE

    # Entre la borne inférieure de non compliance et une heure d'avance: SI d'avance
    if ecart <= lower_si:
        return _SCORE_AVANCE_SI

    # Entre la borne haute de non compliance et une heure de retard: SI de retard
    if ecart >= upper_si:
        return _SCORE_RETARD_SI

    if ecart <= compliance_avance:
        return _SCORE_CONFORME_AVANCE

    if ecart <= compliance_retard:
        return _SCORE_CONFORME_RETARD

    if ecart <= semi_compliance:
        return score_semi_conforme

    return score_non_conforme
