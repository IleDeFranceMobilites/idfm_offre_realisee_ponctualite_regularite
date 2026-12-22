from datetime import timedelta

import numpy as np
import pandas as pd

from offre_realisee.config.offre_realisee_config import MesurePonctualite, FrequenceType

FREQUENCY_THRESHOLD = timedelta(hours=1)
FREQUENCY_NB_PASSAGES_SUIVANTS = 5


def masque_haute_frequence(heures_theoriques: np.ndarray) -> np.ndarray:
    """Indique les passages en haute fréquence : moins de FREQUENCY_THRESHOLD avec le 5e passage suivant.

    Parameters
    ----------
    heures_theoriques : ndarray
        Heures théoriques (datetime64) d'un arrêt, triées et sans valeurs manquantes.
    """
    ecarts_avec_passage_suivant = (
        heures_theoriques[FREQUENCY_NB_PASSAGES_SUIVANTS:] - heures_theoriques[:-FREQUENCY_NB_PASSAGES_SUIVANTS]
    )

    # Les derniers passages n'ont pas de 5e passage suivant : ils restent à False
    est_haute_frequence = np.zeros(len(heures_theoriques), dtype=bool)
    est_haute_frequence[:-FREQUENCY_NB_PASSAGES_SUIVANTS] = (
        ecarts_avec_passage_suivant < np.timedelta64(FREQUENCY_THRESHOLD)
    )

    return est_haute_frequence


def add_frequency(df_by_stop: pd.DataFrame) -> pd.DataFrame:
    """Ajout d'une colonne de fréquence aux données de ponctualité par arrêt.

    Cette fonction prend en entrée un DataFrame contenant des données de ponctualité par arrêt et ajoute une colonne
    indiquant la fréquence de passage pour chaque enregistrement. La fréquence est déterminée en comparant la différence
    entre l'heure théorique actuelle et celle du cinquième passage suivant. Si cette différence est inférieure au seuil
    FREQUENCY_THRESHOLD (défini à 1h), la fréquence est considérée comme haute (HF), sinon elle est considérée comme
    basse (BF). Elle retourne le DataFrame modifié avec la colonne de fréquence ajoutée.

    Parameters
    ----------
    df_by_stop : pd.DataFrame
        DataFrame contenant les données de ponctualité par arrêt.

    Returns
    -------
    df_by_stop : DataFrame
        DataFrame modifié avec une colonne de fréquence ajoutée.
    """
    df_by_stop = df_by_stop.sort_values(by=MesurePonctualite.heure_theorique)
    heure_theorique_col = df_by_stop[MesurePonctualite.heure_theorique]

    heures_renseignees = heure_theorique_col.dropna()
    est_haute_frequence = masque_haute_frequence(heures_renseignees.values)
    index_haute_frequence = heures_renseignees.index[est_haute_frequence]

    df_by_stop.loc[heure_theorique_col.notna(), MesurePonctualite.frequence] = FrequenceType.basse_frequence
    df_by_stop.loc[index_haute_frequence, MesurePonctualite.frequence] = FrequenceType.haute_frequence

    if len(index_haute_frequence) > 0:
        df_by_stop[MesurePonctualite.tag_frequence] = FrequenceType.haute_frequence
    else:
        df_by_stop[MesurePonctualite.tag_frequence] = FrequenceType.basse_frequence

    return df_by_stop
