import numpy as np
import pandas as pd

from offre_realisee.config.offre_realisee_config import MesureRegularite


def sort_heures(heures: pd.Series) -> np.ndarray:
    """Retourne les heures non nulles, triées, au format numpy datetime64 (UTC)."""
    heures_utc = pd.to_datetime(heures, utc=True).values
    heures_renseignees = heures_utc[~np.isnat(heures_utc)]

    return np.sort(heures_renseignees)


def match_heures_triees(heure_theorique_sorted: np.ndarray, heure_reelle_sorted: np.ndarray) -> dict[str, np.ndarray]:
    """Associe à chaque heure réelle ses heures théoriques inférieure et supérieure (tableaux numpy).

    Parameters
    ----------
    heure_theorique_sorted : np.ndarray
        Heures théoriques d'un arrêt, triées et sans valeur nulle (cf. sort_heures).
    heure_reelle_sorted : np.ndarray
        Heures réelles d'un arrêt, triées et sans valeur nulle (cf. sort_heures).

    Returns
    ----------
    matching : dict
        Colonnes du matching : un tableau par colonne, une valeur par heure réelle.
    """
    indices_superieur = np.searchsorted(heure_theorique_sorted, heure_reelle_sorted)
    indices_inferieur = indices_superieur - 1

    # If there are several real values lower than the first theoretical value,
    # compare the difference with the second theoretical time
    indices_superieur[1:][indices_superieur[1:] == 0] = 1

    # Intervalles avec le passage précédent
    intervalle_vide = np.array(['NaT'], dtype='timedelta64[ns]')
    diff_theorique = np.concatenate([intervalle_vide, np.diff(heure_theorique_sorted), intervalle_vide])
    diff_reelle = np.concatenate([intervalle_vide, np.diff(heure_reelle_sorted)])

    # La première heure n'est pas assignable pour une comparaison, elle ne possède pas de valeur d'intervalle.
    # La dernière valeur (NaT) sert de padding aux indices hors bornes.
    heure_vide = np.array(['NaT'], dtype=heure_theorique_sorted.dtype)
    heure_theorique = np.concatenate([heure_vide, heure_theorique_sorted[1:], heure_vide])

    return {
        MesureRegularite.heure_reelle: heure_reelle_sorted,
        MesureRegularite.difference_reelle: diff_reelle,
        MesureRegularite.heure_theorique_inf: heure_theorique[indices_inferieur],
        MesureRegularite.difference_theorique_inf: diff_theorique[indices_inferieur],
        MesureRegularite.heure_theorique_sup: heure_theorique[indices_superieur],
        MesureRegularite.difference_theorique_sup: diff_theorique[indices_superieur],
    }


def formate_to_dataframe(matching: dict[str, np.ndarray]) -> pd.DataFrame:
    """Construit le DataFrame du matching, avec les heures localisées en UTC.

    Parameters
    ----------
    matching : dict
        Colonnes du matching (cf. match_heures_triees).

    Returns
    ----------
    matching_df : pd.DataFrame
        DataFrame formaté
    """
    matching_df = pd.DataFrame(matching)

    for col in [MesureRegularite.heure_reelle, MesureRegularite.heure_theorique_inf,
                MesureRegularite.heure_theorique_sup]:
        matching_df[col] = matching_df[col].dt.tz_localize('UTC')

    return matching_df


def matching_heure_theorique_reelle_regularite(df_by_stop: pd.DataFrame) -> pd.DataFrame:
    """Assigne de façon optimale une heure réelle à une heure théorique inférieure (c'est-à-dire l'heure théorique de
    passage précédente) une heure théorique supérieure (c'est-à-dire l'heure de passage suivante).
    Les différences (c'est-à-dire l'intervalle de temps entre les passages) réels, théoriques inf. et théoriques sup.
    sont calculés.

    Parameters
    ----------
    df_by_stop : DataFrame
        DataFrame qui contient tous les passages d'un même arrêt d'une même ligne

    Returns
    ----------
    matching_array : DataFrame
        DataFrame qui contient les heures réelles, les heures théoriques inférieures et supérieures associées et les
        différences réelles, théoriques inf. et théoriques sup.
    """
    return formate_to_dataframe(match_heures_triees(
        sort_heures(df_by_stop[MesureRegularite.heure_theorique]),
        sort_heures(df_by_stop[MesureRegularite.heure_reelle]),
    ))
