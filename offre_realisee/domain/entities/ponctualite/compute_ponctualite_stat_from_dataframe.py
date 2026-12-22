from offre_realisee.config.input_config import InputColumns
from offre_realisee.config.logger import logger
from offre_realisee.config.offre_realisee_config import MesurePonctualite, FrequenceType
from offre_realisee.domain.entities.add_frequency import masque_haute_frequence
from offre_realisee.domain.entities.drop_duplicates_heure_theorique import drop_duplicates_heure_theorique
from offre_realisee.domain.entities.ponctualite.process_stop_ponctualite import process_stops_ponctualite
from offre_realisee.domain.entities.ponctualite.stat_compliance_score_ponctualite import (
    stat_compliance_score_ponctualite)

import numpy as np
import pandas as pd


def compute_ponctualite_stat_from_dataframe(
    df_offre_realisee: pd.DataFrame, metadata_cols: list[str] = []
) -> pd.DataFrame:
    """Calcule les statistiques de ponctualité à partir d'un DataFrame d'offre réalisée.
    Ajoute le nombre de courses théoriques basé sur l'unicité des course_id. par ligne pour une journée
    Ajoute le nombre de non passages aux arrêts : nombre de passages théoriques - nombre de passages réels.


    Parameters
    ----------
    df_offre_realisee : DataFrame
        DataFrame contenant les données d'offre réalisée.
    metadata_cols: list[str]
        Colonnes contenant des méta informations invariables par lignes qui doivent être conservées, par défaut à [].

    Returns
    -------
    df : DataFrame
        DataFrame contenant les statistiques de conformité pour chaque ligne.
    """
    nb_courses = (
        df_offre_realisee[df_offre_realisee[InputColumns.heure_theorique].notna()]
        .groupby(InputColumns.ligne)[InputColumns.course_id]
        .nunique()
        .reset_index()
        .rename(columns={InputColumns.course_id: MesurePonctualite.nb_courses_theoriques})
    )
    # La course n'est conservée que pour les passages théoriques (plafonnement des SI absence par course)
    df_offre_realisee = df_offre_realisee.assign(**{
        InputColumns.course_id: df_offre_realisee[InputColumns.course_id].where(
            df_offre_realisee[InputColumns.heure_theorique].notna())
    })

    df_offre_realisee = drop_duplicates_heure_theorique(df_offre_realisee)

    df_by_stops, tailles_arrets = _regroupe_par_arret(df_offre_realisee)

    logger.debug('Ponctualite')
    df_concat_ponctualite = process_stops_ponctualite(df_by_stops, tailles_arrets)

    df = stat_compliance_score_ponctualite(df=df_concat_ponctualite, metadata_cols=metadata_cols)
    df = df.merge(nb_courses, on=MesurePonctualite.ligne, how='left')
    df[MesurePonctualite.non_passage_arret] = (
        df[MesurePonctualite.nombre_theorique] - df[MesurePonctualite.nombre_reel]
    )
    return df


def _regroupe_par_arret(df_offre_realisee: pd.DataFrame) -> tuple[pd.DataFrame, list[int]]:
    """Ordonne les lignes par (ligne, sens, arrêt) puis heure théorique et ajoute la fréquence.

    Équivaut à un add_frequency par arrêt, sans créer de DataFrame intermédiaire.
    Retourne le DataFrame ordonné et le nombre de lignes de chaque arrêt.
    """
    heures_theoriques = df_offre_realisee[InputColumns.heure_theorique].values
    frequences = np.full(len(df_offre_realisee), np.nan, dtype=object)
    positions_triees_par_arret = []

    for positions_arret in _positions_par_arret(df_offre_realisee):
        # Même tri que sort_values : quicksort sur les valeurs renseignées, valeurs manquantes à la fin
        sans_heure = np.isnat(heures_theoriques[positions_arret])
        positions_avec_heure = positions_arret[~sans_heure]
        ordre_horaire = np.argsort(heures_theoriques[positions_avec_heure], kind='quicksort')
        positions_avec_heure = positions_avec_heure[ordre_horaire]

        positions_triees_par_arret.append(np.concatenate([positions_avec_heure, positions_arret[sans_heure]]))

        frequences[positions_avec_heure] = np.where(
            masque_haute_frequence(heures_theoriques[positions_avec_heure]),
            FrequenceType.haute_frequence, FrequenceType.basse_frequence)

    ordre = np.concatenate(positions_triees_par_arret)
    df_by_stops = df_offre_realisee.iloc[ordre].assign(**{MesurePonctualite.frequence: frequences[ordre]})
    tailles_arrets = [len(positions_arret) for positions_arret in positions_triees_par_arret]

    return df_by_stops, tailles_arrets


def _positions_par_arret(df_offre_realisee: pd.DataFrame) -> list[np.ndarray]:
    """Retourne, pour chaque (ligne, sens, arrêt), les positions de ses lignes dans le DataFrame.

    Les arrêts sont dans l'ordre du groupby. Les lignes dont la ligne, le sens ou l'arrêt est manquant sont exclues.
    """
    numeros_arrets = df_offre_realisee.groupby(by=[
        InputColumns.ligne, InputColumns.sens, InputColumns.arret
    ]).ngroup().fillna(-1).to_numpy()

    positions = np.argsort(numeros_arrets, kind='stable')
    positions = positions[numeros_arrets[positions] >= 0]
    debuts_arrets = np.flatnonzero(np.diff(numeros_arrets[positions])) + 1

    return np.split(positions, debuts_arrets)
