import pandas as pd

from offre_realisee.config.input_config import InputColumns


def drop_stop_without_real_time(df: pd.DataFrame) -> pd.DataFrame:
    """Supprime les arrêts sans heure réelle du DataFrame.
    Un arrêt sans aucune heure réelle n'est pas pris en compte, il peut s'agir d'un arrêt non desservi.

    Parameters
    ----------
    df : DataFrame
        DataFrame ayant une colonne d'heure réelle.

    Returns
    -------
    df : DataFrame
        DataFrame filtré excluant les arrêts sans heure réelle.
    """
    if df[InputColumns.heure_reelle].isna().all():
        return df

    a_une_heure_reelle = df[InputColumns.heure_reelle].notna()
    arrets_desservis = df.loc[a_une_heure_reelle, InputColumns.arret].dropna().unique()

    return df[df[InputColumns.arret].isin(arrets_desservis)]
