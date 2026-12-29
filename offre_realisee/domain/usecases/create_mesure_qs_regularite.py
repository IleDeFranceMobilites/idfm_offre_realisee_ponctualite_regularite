from datetime import date
from functools import partial

from offre_realisee.config.logger import logger
from offre_realisee.config.offre_realisee_config import MesureType
from offre_realisee.domain.entities.drop_stop_without_real_time import drop_stop_without_real_time
from offre_realisee.domain.port.file_system_handler import FileSystemHandler
from offre_realisee.domain.usecases.calcul_en_parallele import calcule_par_lots_de_lignes, traite_plage_de_dates
from offre_realisee.domain.entities.regularite.compute_regularite_stat_from_dataframe import (
    compute_regularite_stat_from_dataframe)


NUMBER_OF_PARALLEL_PROCESS = 6


def create_mesure_qs_regularite(
        file_system_handler: FileSystemHandler,
        date: date, dsp: str = "", ligne: str = "", metadata_cols: list[str] = [], n_thread: int = 1
):
    """Crée et sauvegarde les mesures de qualité de service de type régularité.

    Cette fonction récupère les données d'offre réalisée pour une date donnée, effectue des calculs de régularité pour
    chaque arrêt, agrège les résultats et sauvegarde le DataFrame résultant.

    Parameters
    ----------
    file_system_handler : FileSystemHandler
        Gestionnaire du système de fichiers.
    date : date
        Date pour laquelle les mesures de qualité de service doivent être calculées.
    dsp : str
        DSP pour laquelle les mesures de qualité de service doivent être calculées, par défaut à "".
    ligne : str
        Ligne pour laquelle les mesures de qualité de service doivent être calculées, par défaut à "".
    metadata_cols: list[str]
        Colonnes contenant des méta informations invariables par lignes qui doivent être conservées, par défaut à [].
    n_thread: int
        Nombre de processus en parallèle, les lignes de la journée étant réparties entre eux, par défaut à 1.
    """

    logger.info(f'Process: {date.strftime("%Y-%m-%d")}')

    try:
        df_offre_realisee = file_system_handler.get_daily_offre_realisee(date=date, dsp=dsp, ligne=ligne)
    except FileNotFoundError:
        logger.info(f'No data to process for {date.strftime("%Y-%m-%d")}, for dsp {dsp}')
        return

    # Un arrêt sans aucune heure réelle n'est pas pris en compte, il peut s'agir d'un arrêt non desservi.
    df_offre_realisee = drop_stop_without_real_time(df_offre_realisee)

    df_stat_regularite = calcule_par_lots_de_lignes(
        df_offre_realisee,
        partial(compute_regularite_stat_from_dataframe, metadata_cols=metadata_cols),
        n_thread=n_thread)

    # Si le dataframe ne contient pas suffisament de données pour calculer de la régulartié, on ne sauvegarde rien
    if df_stat_regularite.empty:
        logger.info(f'No data to save on regularity for {date.strftime("%Y-%m-%d")}, for dsp {dsp} and ligne {ligne}')
        return

    file_system_handler.save_daily_mesure_qs(
        df_mesure_qs=df_stat_regularite, date=date, dsp=dsp, mesure_type=MesureType.regularite
    )


def create_mesure_qs_regularite_date_range(
        file_system_handler: FileSystemHandler,
        date_range: tuple[date, date], dsp: str = "", ligne: str = "", metadata_cols: list[str] = [],
        n_thread: int = NUMBER_OF_PARALLEL_PROCESS
) -> None:
    """Appelle la fonction create_mesure_qs_regularite sur une plage de date, en parallélisant les calculs.

    Parameters
    ----------
    file_system_handler : FileSystemHandler
        Gestionnaire du système de fichiers.
    date_range : date
        Dates de début et de fin pour laquelle les mesures de qualité de service doivent être calculées.
    dsp : str
        DSP pour laquelle les mesures de qualité de service doivent être calculées, par défaut à "".
    ligne : str
        Ligne pour laquelle les mesures de qualité de service doivent être calculées, par défaut à "".
    n_thread: int
        Nombre de processus en parallèle.
    """
    create_mesure_qs_regularite_partial = partial(
        create_mesure_qs_regularite,
        file_system_handler=file_system_handler, dsp=dsp, ligne=ligne, metadata_cols=metadata_cols,
    )

    traite_plage_de_dates(create_mesure_qs_regularite_partial, date_range, n_thread)
