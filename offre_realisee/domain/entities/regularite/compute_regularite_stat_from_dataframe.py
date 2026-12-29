from collections import defaultdict

import numpy as np
import pandas as pd

from offre_realisee.config.input_config import InputColumns
from offre_realisee.config.logger import logger
from offre_realisee.config.offre_realisee_config import MesureRegularite
from offre_realisee.domain.entities.add_frequency import masque_haute_frequence
from offre_realisee.domain.entities.drop_duplicates_heure_theorique import drop_duplicates_heure_theorique
from offre_realisee.domain.entities.regularite.process_stop_regularite import score_stops_regularite
from offre_realisee.domain.entities.regularite.matching_heure_theorique_reelle_regularite import (
    match_heures_triees, sort_heures)
from offre_realisee.domain.entities.regularite.stat_compliance_score_regularite import stat_compliance_score_regularite


def compute_regularite_stat_from_dataframe(
        df_offre_realisee: pd.DataFrame, metadata_cols: list[str] = [],
) -> pd.DataFrame:
    """Calcule les statistiques de régularité à partir d'un DataFrame d'offre réalisée.

    Ajoute le nombre de courses théoriques basé sur l'unicité des course_id. par ligne pour une journée
    Ajoute le nombre de non passages aux arrêts : nombre de passages théoriques - nombre de passages réels.

    Parameters
    ----------
    df_offre_realisee : DataFrame
        DataFrame contenant les données d'offre réalisée.
    metadata_cols: list[str]
        Colonnes contenant des méta informations invariables par lignes qui doivent être conservées, par défaut à [].
    """
    nb_courses = (
        df_offre_realisee[df_offre_realisee[InputColumns.heure_theorique].notna()]
        .groupby(InputColumns.ligne)[InputColumns.course_id]
        .nunique()
        .reset_index()
        .rename(columns={InputColumns.course_id: MesureRegularite.nb_courses_theoriques})
    )

    df_offre_realisee = drop_duplicates_heure_theorique(df_offre_realisee)

    df_grouped = df_offre_realisee.groupby(by=[
        InputColumns.ligne, InputColumns.sens, InputColumns.arret
    ])

    matchings = []
    metadata_by_stop = []
    theorique_passages_by_lignes = defaultdict(int)
    any_high_frequency_on_lignes = defaultdict(bool)

    # Préparation de chaque arrêt : le calcul des scores est fait ensuite, pour tous les arrêts à la fois
    for (ligne, sens, arret), df_by_stop in df_grouped:
        logger.debug(f'Process: ligne {ligne} - sens {sens} - arret {arret}')

        heures_theoriques = sort_heures(df_by_stop[InputColumns.heure_theorique])
        heures_reelles = sort_heures(df_by_stop[InputColumns.heure_reelle])

        # Haute fréquence : au moins un passage à moins d'une heure du 5e suivant (cf. add_frequency)
        if masque_haute_frequence(heures_theoriques).any():
            any_high_frequency_on_lignes[ligne] = True

        #  Il faut au moins 2 passages théoriques et 2 passages réels pour calculer un score de régularité
        if len(heures_theoriques) <= 1 or len(heures_reelles) <= 1:
            continue

        matchings.append(match_heures_triees(heures_theoriques, heures_reelles))
        theorique_passages_by_lignes[ligne] += len(heures_theoriques)

        metadata = {MesureRegularite.ligne: ligne, MesureRegularite.sens: sens, MesureRegularite.arret: arret}
        metadata.update(_extrait_metadata_arret(df_by_stop, metadata_cols))
        metadata_by_stop.append(metadata)

    if not matchings:
        return pd.DataFrame()

    # Les scores sont calculés en une seule fois pour tous les arrêts, bien plus rapide qu'arrêt par arrêt
    df_scores = score_stops_regularite(matchings)

    # Répète les métadonnées de chaque arrêt sur chacune de ses lignes de score
    nb_passages_par_arret = [len(matching[MesureRegularite.heure_reelle]) for matching in matchings]
    numero_arret_par_ligne = np.repeat(np.arange(len(matchings)), nb_passages_par_arret)
    df_metadata = pd.DataFrame(metadata_by_stop).iloc[numero_arret_par_ligne].reset_index(drop=True)

    df_concat_regularite = pd.concat([df_scores, df_metadata], axis=1)

    df = stat_compliance_score_regularite(
        df_concat_regularite, theorique_passages_by_lignes, any_high_frequency_on_lignes, metadata_cols=metadata_cols)
    if df.empty:
        return pd.DataFrame()

    df = df.merge(nb_courses, on=MesureRegularite.ligne, how='left')
    df[MesureRegularite.non_passage_arret] = (
        df[MesureRegularite.nombre_theorique] - df[MesureRegularite.nombre_reel]
    )
    return df


def _extrait_metadata_arret(df_by_stop: pd.DataFrame, metadata_cols: list[str]) -> dict:
    """Retourne les métadonnées d'un arrêt, lues sur son premier passage théorique."""
    if not metadata_cols:
        return {}

    premier_passage = df_by_stop.sort_values(by=InputColumns.heure_theorique).iloc[:1]

    return {col: premier_passage[col].iloc[0] for col in metadata_cols}
