from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from typing import Iterable, Optional, Union

import pandas as pd

from offre_realisee.config.aggregation_config import AggregationLevel
from offre_realisee.config.logger import logger
from offre_realisee.config.offre_realisee_config import MESURE_TYPE, MesureType
from offre_realisee.domain.entities.aggregation.aggregate_df import aggregate_df
from offre_realisee.domain.entities.aggregation.generate_date_aggregation_lists import (
    generate_date_aggregation_lists)
from offre_realisee.domain.entities.aggregation.generate_suffix_by_aggregation import generate_suffix_by_aggregation
from offre_realisee.domain.port.file_system_handler import FileSystemHandler


def aggregate_mesure_qs(file_system_handler: FileSystemHandler, date_range: tuple[datetime, datetime], dsp: str,
                        aggregation_level: Union[AggregationLevel, Iterable[AggregationLevel]],
                        mesure_type: MesureType,
                        periode_ete: tuple[date, date],
                        list_journees_exceptionnelles: Optional[list[datetime]] = None,
                        window_name: str = "", read_options: Optional[dict] = None,
                        write_options: Optional[dict] = None, n_thread: int = 1) -> None:
    """Agrège les mesures journalières de la qualité de service et les sauvegarde selon les spécifications fournies.

    Agrège les dates contenu dans la plage de données date_range en fonction du type de mesure: ponctualité ou
    régularité.

    Parameters
    ----------
    file_system_handler : FileSystemHandler
        Gestionnaire du système de fichiers.
    date_range : Tuple[datetime, datetime]
        Plage de dates pour l'agrégation.
    dsp : str
        DSP à agréger.
    aggregation_level : AggregationLevel | Iterable[AggregationLevel]
        Niveau(x) d'agrégation des données. Passer plusieurs niveaux en un seul appel évite de relire les mesures
        journalières pour chacun d'eux.
    mesure_type : MesureType
        Type de mesure à agréger (ponctualite ou regularite).
    periode_ete : tuple[date, date]
        Période d'été sous forme de tuple (début, fin) - Requis si l'aggregation concerne une period.
    list_journees_exceptionnelles : Optional[List[datetime]]
        La liste des journées exceptionnelles à exclure (ex: émeutes, grèves...). Par défaut, cette liste est vide.
    window_name : Optional[str]
        Nom de la fenêtre d'aggregation, optionnel par défaut égal à ""
    read_options : Optional[dict]
        Options complémentaires de lecture.
    write_options : Optional[dict]
        Options complémentaires d'écriture.
    n_thread : int
        Nombre de threads pour la lecture des mesures journalières. Par défaut 1.
    """
    read_options = read_options or {}
    write_options = write_options or {}
    mesure = MESURE_TYPE[mesure_type]
    aggregation_levels = [aggregation_level] if isinstance(aggregation_level, str) else list(aggregation_level)

    suffix_by_agg = generate_suffix_by_aggregation(
        df_calendrier_scolaire=file_system_handler.get_calendrier_scolaire(),
        periode_ete=periode_ete, window_name=window_name)
    date_lists_by_level = {
        level: generate_date_aggregation_lists(
            date_range=date_range, aggregation_level=level, suffix_by_agg=suffix_by_agg,
            list_journees_exceptionnelles=list_journees_exceptionnelles)
        for level in aggregation_levels
    }

    # Chaque jour est lu une seule fois, quel que soit le nombre de niveaux d'agrégation qui l'utilisent.
    dates_to_read = sorted({d for date_lists in date_lists_by_level.values()
                            for date_list in date_lists.values() for d in date_list})
    daily_mesures = _read_daily_mesures(file_system_handler, dates_to_read, dsp, mesure_type, read_options, n_thread)

    for level, date_lists in date_lists_by_level.items():
        for suffix, date_list in date_lists.items():
            logger.info(f"Processing {mesure_type} aggregation: {level} {suffix}")
            mesure_list = [daily_mesures[d] for d in date_list if d in daily_mesures]

            if mesure_list:
                df_aggregated = aggregate_df(pd.concat(mesure_list), mesure)
            else:
                df_aggregated = pd.DataFrame(columns=mesure.column_order_agregated)

            file_system_handler.save_mesure_qs_by_aggregation(
                df_mesure_qs=df_aggregated,
                suffix=suffix,
                date_range=date_range,
                dsp=dsp,
                aggregation_level=level,
                mesure_type=mesure_type,
                periode_ete=periode_ete,
                list_journees_exceptionnelles=list_journees_exceptionnelles,
                window_name=window_name,
                **write_options,
            )


def _read_daily_mesures(file_system_handler: FileSystemHandler, dates: list[date], dsp: str,
                        mesure_type: MesureType, read_options: dict, n_thread: int) -> dict[date, pd.DataFrame]:
    """Lit les mesures journalières des dates données, en parallèle, et ne conserve que les DataFrames non vides.

    La lecture des CSV journaliers est dominée par les entrées/sorties : des threads suffisent à la paralléliser.
    """
    def read(date_to_agg: date) -> pd.DataFrame:
        return file_system_handler.get_daily_mesure_qs(
            date=date_to_agg, dsp=dsp, mesure_type=mesure_type, **read_options)

    with ThreadPoolExecutor(max_workers=max(n_thread, 1)) as executor:
        dfs = executor.map(read, dates)
        return {d: df for d, df in zip(dates, dfs) if not df.empty}
