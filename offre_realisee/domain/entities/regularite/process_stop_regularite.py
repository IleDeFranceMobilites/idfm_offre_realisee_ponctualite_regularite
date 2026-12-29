import numpy as np
import pandas as pd

from offre_realisee.config.offre_realisee_config import MesureRegularite
from offre_realisee.domain.entities.regularite.compliance_score import (
    calculate_compliance_score_for_each_borne, choose_best_score)
from offre_realisee.domain.entities.regularite.matching_heure_theorique_reelle_regularite import (
    formate_to_dataframe, match_heures_triees, sort_heures)


def score_stops_regularite(matchings: list[dict[str, np.ndarray]]) -> pd.DataFrame:
    """Calcule en une seule fois les scores de conformité des passages d'un ou plusieurs arrêts.

    Parameters
    ----------
    matchings : list
        Matching de chaque arrêt (cf. match_heures_triees), avec au moins 2 passages réels et 2 théoriques.

    Returns
    ----------
     df_score : DataFrame
        DataFrame qui contient les scores de conformité, les arrêts étant concaténés dans l'ordre de la liste.
    """
    # Met bout à bout les colonnes des matchings de tous les arrêts
    matching_tous_arrets = {
        colonne: np.concatenate([matching[colonne] for matching in matchings])
        for colonne in matchings[0]
    }
    matched_df = formate_to_dataframe(matching_tous_arrets)

    df_score = calculate_compliance_score_for_each_borne(matched_df)

    # Les heures réelles étant triées, le premier passage de chaque arrêt est la première ligne de son bloc
    nb_passages_par_arret = [len(matching[MesureRegularite.heure_reelle]) for matching in matchings]
    index_premiers_passages = np.cumsum([0] + nb_passages_par_arret[:-1])

    return choose_best_score(df_score, index_premiers_passages=index_premiers_passages)


def process_stop_regularite(df_by_stop: pd.DataFrame, metadata_cols: list[str] = []) -> pd.DataFrame:
    """Calcule le score de conformité pour tous les passages d'un arrêt sur la période analysée.
    Les étapes de calcul sont les suivantes :
    1. Association d'un passage à l'heure réelle à 2 passages à l'heure théorique (inf.=précédent, sup.=suivant)
    2. Calcul du score de conformité en fonction de chacun des 2 passages à l'heure théorique
    3. Sélection du score de conformité le plus optimal en fonction des résultats précédents

    Parameters
    ----------
    df_by_stop : DataFrame
        DataFrame qui contient les données de passages réels et théoriques pour un arrêt sur toute la période analysée
    metadata_cols: list[str]
        Colonnes contenant des méta informations invariables par lignes qui doivent être conservées, par défaut à [].

    Returns
    ----------
     df_score : DataFrame
        DataFrame qui contient les scores de conformité pour tous les passages d'un arrêt sur la période analysée
    """
    heure_theorique_sorted = sort_heures(df_by_stop[MesureRegularite.heure_theorique])
    heure_reelle_sorted = sort_heures(df_by_stop[MesureRegularite.heure_reelle])

    #  Il faut au moins 2 passages théoriques et 2 passages réels pour calculer un score de régularité
    if len(heure_theorique_sorted) <= 1 or len(heure_reelle_sorted) <= 1:
        return pd.DataFrame()

    df_score = score_stops_regularite([match_heures_triees(heure_theorique_sorted, heure_reelle_sorted)])

    for metadata_column in metadata_cols:
        df_score[metadata_column] = df_by_stop[metadata_column].iloc[0]

    return df_score
