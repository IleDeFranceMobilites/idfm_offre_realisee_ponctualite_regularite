from datetime import date
from typing import Callable

import numpy as np
import pandas as pd
from multiprocess import Pool

from offre_realisee.config.input_config import InputColumns


def traite_plage_de_dates(
        traite_jour: Callable[..., None], date_range: tuple[date, date], n_thread: int
) -> None:
    """Appelle traite_jour pour chaque jour de la plage, en répartissant le travail sur n_thread processus.

    S'il y a au moins autant de jours que de processus, chaque processus traite des jours entiers.
    Sinon, les jours sont traités un par un et chacun est réparti entre les processus (cf. calcule_par_lots_de_lignes).

    Parameters
    ----------
    traite_jour : Callable
        Fonction qui traite un jour. Elle prend la date `date` et le nombre de processus `n_thread`.
    date_range : tuple[date, date]
        Dates de début et de fin à traiter.
    n_thread : int
        Nombre de processus en parallèle.
    """
    dates = pd.date_range(start=date_range[0], end=date_range[1])

    if len(dates) >= n_thread:
        with Pool(processes=n_thread) as pool:
            pool.map(lambda jour: traite_jour(date=jour, n_thread=1), dates)
    else:
        for jour in dates:
            traite_jour(date=jour, n_thread=n_thread)


def calcule_par_lots_de_lignes(
        df_offre_realisee: pd.DataFrame, calcule_stat: Callable[[pd.DataFrame], pd.DataFrame], n_thread: int
) -> pd.DataFrame:
    """Calcule les statistiques par ligne en répartissant les lignes en n_thread lots, calculés en parallèle.

    Les statistiques d'une ligne ne dépendent que de ses propres données : le résultat est le même que si tout était
    calculé d'un seul bloc.

    Parameters
    ----------
    df_offre_realisee : DataFrame
        DataFrame contenant les données d'offre réalisée.
    calcule_stat : Callable
        Fonction qui calcule les statistiques, une ligne par ligne de transport, d'un DataFrame d'offre réalisée.
    n_thread : int
        Nombre de processus en parallèle.

    Returns
    -------
    df : DataFrame
        DataFrame des statistiques, une ligne par ligne de transport, triées par ligne.
    """
    if n_thread == 1:
        return calcule_stat(df_offre_realisee)

    lots = repartis_lignes_en_lots(df_offre_realisee, n_thread)

    # Les données sont transmises aux processus à leur création plutôt qu'à chaque lot, ce qui évite de les
    # copier (sérialiser) pour chaque lot.
    with Pool(
            processes=n_thread, initializer=_initialise_processus, initargs=(df_offre_realisee, calcule_stat)
    ) as pool:
        stats = pool.map(_calcule_lot, lots)

    # Un lot peut ne donner aucune statistique (ex. régularité : aucune ligne en haute fréquence dans le lot).
    stats_non_vides = [stat for stat in stats if not stat.empty]
    if not stats_non_vides:
        return pd.DataFrame()

    # Tri stable : si une ligne a plusieurs résultats, ils restent dans l'ordre où le lot les a calculés.
    return pd.concat(stats_non_vides).sort_values(InputColumns.ligne, kind='stable').reset_index(drop=True)


def repartis_lignes_en_lots(df_offre_realisee: pd.DataFrame, nombre_lots: int) -> list[list[str]]:
    """Répartit les lignes de transport en lots de taille équilibrée.

    Les lignes, de la plus volumineuse à la moins volumineuse, sont ajoutées une à une au lot le moins rempli.

    Parameters
    ----------
    df_offre_realisee : DataFrame
        DataFrame contenant les données d'offre réalisée.
    nombre_lots : int
        Nombre de lots souhaité.

    Returns
    -------
    lots : list[list[str]]
        Les lignes de transport de chaque lot. Un lot vide n'est pas renvoyé : s'il y a moins de lignes que de lots
        demandés, il y a moins de lots. Une ligne n'est jamais coupée entre deux lots.
    """
    nombre_passages_par_ligne = df_offre_realisee.groupby(InputColumns.ligne).size().sort_values(ascending=False)

    lots = [[] for _ in range(nombre_lots)]
    taille_des_lots = np.zeros(nombre_lots, dtype=int)

    for ligne, nombre_passages in nombre_passages_par_ligne.items():
        lot_le_moins_rempli = taille_des_lots.argmin()
        lots[lot_le_moins_rempli].append(ligne)
        taille_des_lots[lot_le_moins_rempli] += nombre_passages

    return [lot for lot in lots if lot]


def _initialise_processus(df_offre_realisee: pd.DataFrame, calcule_stat: Callable) -> None:
    """Garde les données et le calcul dans le processus : ils sont ensuite utilisés par _calcule_lot."""
    global _df_offre_realisee, _calcule_stat
    _df_offre_realisee = df_offre_realisee
    _calcule_stat = calcule_stat


def _calcule_lot(lignes: list[str]) -> pd.DataFrame:
    return _calcule_stat(_df_offre_realisee[_df_offre_realisee[InputColumns.ligne].isin(lignes)])
