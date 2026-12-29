import pandas as pd

from offre_realisee.config.input_config import InputColumns
from offre_realisee.config.offre_realisee_config import FrequenceType, MesurePonctualite, ComplianceType, MesureType

_SI_VALUES_SET = {
    ComplianceType.situation_inacceptable_avance,
    ComplianceType.situation_inacceptable_retard,
    ComplianceType.situation_inacceptable_absence
}

# Compte intermédiaire des premiers passages (un par arrêt), utilisé uniquement pour calculer
# NOMBRE_MESURES_REELLES. Jamais exposé en sortie.
_NOMBRE_PREMIERS_PASSAGES = 'NOMBRE_PREMIERS_PASSAGES'

_SEMI_COMPLIANT_HF = ComplianceType.semi_compliant[MesureType.ponctualite][FrequenceType.haute_frequence]
_SEMI_COMPLIANT_BF = ComplianceType.semi_compliant[MesureType.ponctualite][FrequenceType.basse_frequence]
_NOT_COMPLIANT_HF = ComplianceType.not_compliant[MesureType.ponctualite][FrequenceType.haute_frequence]
_NOT_COMPLIANT_BF = ComplianceType.not_compliant[MesureType.ponctualite][FrequenceType.basse_frequence]

_ASSIGNED_VALUES_SET = {
    ComplianceType.compliant_delay,
    ComplianceType.compliant_advance,
    _SEMI_COMPLIANT_HF,
    _SEMI_COMPLIANT_BF,
    _NOT_COMPLIANT_HF,
    _NOT_COMPLIANT_BF,
    ComplianceType.situation_inacceptable_avance,
    ComplianceType.situation_inacceptable_retard,
}


def stat_situation_inacceptable(df: pd.DataFrame) -> pd.DataFrame:
    """Génère les statistiques des Situations Inacceptables (SI) par ligne.

    Cette fonction prend un DataFrame avec des données de ponctualité et calcule les statistiques liées aux SI.
    Elle compte le nombre de SI avance pour chaque arrêt, puis les somme par ligne et sens.
    Les SI de retard et les SI d'absence (passage théorique sans horaire réel attribué) sont plafonnées à 1 par
    course : une course génère une SI dès son premier arrêt en retard inacceptable, ou dès son premier arrêt
    manquant.

    Parameters
    ----------
    df : DataFrame
        DataFrame contenant les données par arrêt, leur score de conformité et le nombre de SI.

    Returns
    -------
    df_si :  DataFrame
        DataFrame contenant les statistiques sur les SI pour chaque ligne.
    """
    resultat = df[MesurePonctualite.resultat]
    par_ligne = df[MesurePonctualite.ligne]

    df_si = pd.DataFrame({
        MesurePonctualite.situation_inacceptable_avance: (
            (resultat == ComplianceType.situation_inacceptable_avance).groupby(par_ligne).sum()
        ),
        MesurePonctualite.situation_inacceptable_retard: _si_plafonnee_par_course(
            df, ComplianceType.situation_inacceptable_retard
        ),
        MesurePonctualite.situation_inacceptable_sans_horaire_reel_attribue: _si_plafonnee_par_course(
            df, ComplianceType.situation_inacceptable_absence
        ),
    }).fillna(0).astype(int)

    df_si[MesurePonctualite.situation_inacceptable_total] = df_si.sum(axis=1)

    return df_si.rename_axis(MesurePonctualite.ligne).reset_index()


def _si_plafonnee_par_course(df: pd.DataFrame, score_si: float) -> pd.Series:
    """Nombre de SI de score `score_si` par ligne, plafonné à 1 par course et par sens.
    Un passage sans course renseignée compte pour une SI."""
    df_si = df[df[MesurePonctualite.resultat] == score_si]
    cles = [df_si[MesurePonctualite.ligne], df_si[MesurePonctualite.sens]]
    courses = df_si[InputColumns.course_id]

    return (courses.groupby(cles).nunique() + courses.isna().groupby(cles).sum()).groupby(level=0).sum()


def stat_compliance_score_ponctualite(df: pd.DataFrame, metadata_cols: list[str] = []) -> pd.DataFrame:
    """Génère les statistiques de conformité pour les données de ponctualité.

    Cette fonction prend un DataFrame avec les scores de conformité et calcule les statistiques liées à ces données.
    Elle renvoie un DataFrame contenant :
    - Le nombre de passage théoriques.
    - Le nombre de passages réelles assignées à une valeur théorique.
    - Le nombre de mesures réelles (NOMBRE_MESURES_REELLES) : nombre de passages réels moins, pour chaque arrêt, son
      premier passage réel assigné de la période analysée (cf. EST_PREMIER_PASSAGE), par cohérence avec la
      régularité.
    - La somme des scores de conformité.
    - Les statistiques sur la conformité (semi-conforme, non-conforme, avance conforme et retard conforme), ainsi que
      le détail des paliers de retard selon la fréquence de la ligne (retard 75% et 25% en haute fréquence,
      retard 50% et non conforme en basse fréquence). Le semi-conforme regroupe les paliers rapportant encore des
      points (75%, 50% et 25%), le non-conforme ne retient que le palier à 0 point.
    - Les statistiques sur les SI (SI avance, SI retard, SI absence, SI total)
    - Le pourcentage de conformité.
    - Le pourcentage de données remontée
    - Le pourcentage de données manquantes.

    Parameters
    ----------
    df : DataFrame
        DataFrame contenant les données par arrêt, leur score de conformité et le nombre de SI.
    metadata_cols: list[str]
        Colonnes contenant des méta informations invariables par lignes qui doivent être conservées, par défaut à [].

    Returns
    -------
    df : DataFrame
        DataFrame contenant les statistiques de conformité pour chaque ligne.
    """
    df_si = stat_situation_inacceptable(df)

    resultat = df[MesurePonctualite.resultat]
    indicateurs = {
        MesurePonctualite.nombre_theorique: resultat.notna(),
        MesurePonctualite.nombre_reel: resultat.isin(_ASSIGNED_VALUES_SET),
        MesurePonctualite.score_de_conformite: resultat.where(~resultat.isin(_SI_VALUES_SET)),
        MesurePonctualite.avance_conforme: resultat == ComplianceType.compliant_advance,
        MesurePonctualite.retard_conforme: resultat == ComplianceType.compliant_delay,
        MesurePonctualite.retard_75_conforme: resultat == _SEMI_COMPLIANT_HF,
        MesurePonctualite.retard_50_conforme: resultat == _SEMI_COMPLIANT_BF,
        MesurePonctualite.retard_25_conforme: resultat == _NOT_COMPLIANT_HF,
        MesurePonctualite.retard_non_conforme: resultat == _NOT_COMPLIANT_BF,
        _NOMBRE_PREMIERS_PASSAGES: df[MesurePonctualite.est_premier_passage],
    }
    df = df.assign(**indicateurs).groupby([MesurePonctualite.ligne] + metadata_cols)[list(indicateurs)].sum()
    df = df.reset_index()

    df[MesurePonctualite.nombre_mesures_reelles] = (
        df[MesurePonctualite.nombre_reel] - df[_NOMBRE_PREMIERS_PASSAGES]
    )
    df = df.drop(columns=[_NOMBRE_PREMIERS_PASSAGES])

    # Les paliers de retard rapportant encore des points se cumulent en semi-conforme, y compris le
    # palier à 0.25 point en haute fréquence ; seul le palier à 0 point reste non conforme.
    df[MesurePonctualite.semi_conforme] = (
        df[MesurePonctualite.retard_75_conforme]
        + df[MesurePonctualite.retard_50_conforme]
        + df[MesurePonctualite.retard_25_conforme]
    )
    df[MesurePonctualite.non_conforme] = df[MesurePonctualite.retard_non_conforme]

    df = df.merge(df_si, on=[MesurePonctualite.ligne])

    df[MesurePonctualite.taux_de_conformite] = round(
        df[MesurePonctualite.score_de_conformite] / df[MesurePonctualite.nombre_theorique] * 100, 2
    )

    df[MesurePonctualite.taux_de_situation_innaceptable] = round(
        df[MesurePonctualite.situation_inacceptable_total] / df[MesurePonctualite.nombre_theorique] * 100, 2
    )

    df[MesurePonctualite.taux_absence_de_donnees] = round(
        (df[MesurePonctualite.nombre_theorique] - df[MesurePonctualite.nombre_reel]) /
        df[MesurePonctualite.nombre_theorique] * 100, 2
    )

    df[MesurePonctualite.taux_de_remontee_sae] = round(
        df[MesurePonctualite.nombre_reel] / df[MesurePonctualite.nombre_theorique] * 100, 2
    )

    return df
