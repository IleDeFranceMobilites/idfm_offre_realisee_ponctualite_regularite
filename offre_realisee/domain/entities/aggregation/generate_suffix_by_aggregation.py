from datetime import date, datetime
from functools import lru_cache
from typing import Callable
from zoneinfo import ZoneInfo

import pandas as pd
from workalendar.europe import France

from offre_realisee.config.aggregation_config import AggregationLevel, PeriodeName, CalendrierScolaireColumns


IDF_TIMEZONE = ZoneInfo("Europe/Paris")


def get_period_name(date: date, df_calendrier_scolaire: pd.DataFrame, periode_ete: tuple[date, date]) -> str:
    """
    Récupère le nom de la période en fonction de la date donnée et du calendrier scolaire.
    La période peut être 'plein_trafic', 'vacances_scolaires', 'ete' ou 'scolaire'.

    Parameters
    ----------
    date : date
        La date pour laquelle nous voulons récupérer le nom de la période.
    df_calendrier_scolaire : DataFrame
        DataFrame contenant le calendrier scolaire.
    periode_ete : tuple[date, date]
        Période d'été sous forme de tuple (début, fin).
    """

    return _get_period_name_from_vacances(date, _extract_vacances_intervals(df_calendrier_scolaire), periode_ete)


def _extract_vacances_intervals(df_calendrier_scolaire: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Extrait les intervalles [début, fin[ des vacances scolaires du calendrier, avec des dates déjà parsées.

    Fait une seule fois par agrégation, plutôt qu'à chaque date : le filtrage et le parsing du calendrier scolaire
    sont la partie coûteuse du calcul de la période.
    """
    df_vacances = df_calendrier_scolaire[
        df_calendrier_scolaire[CalendrierScolaireColumns.description].str.startswith('Vacances')]
    return list(zip(
        pd.to_datetime(df_vacances[CalendrierScolaireColumns.start_date]),
        pd.to_datetime(df_vacances[CalendrierScolaireColumns.end_date]),
    ))


def _get_period_name_from_vacances(date: date, vacances_intervals: list[tuple[pd.Timestamp, pd.Timestamp]],
                                   periode_ete: tuple[date, date]) -> str:
    """Comme get_period_name, mais à partir des intervalles de vacances déjà extraits du calendrier scolaire."""
    if periode_ete[0] <= date <= periode_ete[1]:
        return PeriodeName.ete

    date_as_localized_datetime = datetime(date.year, date.month, date.day, tzinfo=IDF_TIMEZONE)
    if any(start <= date_as_localized_datetime < end for start, end in vacances_intervals):
        return PeriodeName.vacances_scolaires
    return PeriodeName.plein_trafic


def generate_suffix_by_aggregation(
    df_calendrier_scolaire: pd.DataFrame, periode_ete: tuple[date, date] | None = None, window_name: str = ""
) -> dict:
    """
    Génère un dictionnaire de suffixes basés sur la date et le calendrier scolaire.

    Parameters
    ----------
    df_calendrier_scolaire : pd.DataFrame
        DataFrame contenant le calendrier scolaire.
    periode_ete : tuple[date, date], optional
        Période d'été sous forme de tuple (début, fin) - Requis si l'aggregation concerne une period.
    window_name : str, optional
        Nom de la fenêtre, par défaut "".
        Si une fenêtre est spécifiée, elle sera ajoutée au suffixe pour les niveaux d'agrégation
        'by_period_weekdays_window'.

    Returns
    -------
    dict
        Dictionnaire contenant les suffixes pour chaque niveau d'agrégation.
    """
    calendrier = France()

    @lru_cache(maxsize=1)
    def vacances_intervals() -> list[tuple[pd.Timestamp, pd.Timestamp]]:
        # Extrait au premier besoin seulement : les niveaux sans période n'utilisent pas le calendrier scolaire.
        return _extract_vacances_intervals(df_calendrier_scolaire)

    def period_name(x: date) -> str:
        return _get_period_name_from_vacances(x, vacances_intervals(), periode_ete)

    suffix_by_agg: dict[str, Callable[[date], str]] = {
        AggregationLevel.by_month: lambda x: x.strftime('%Y_%m'),
        AggregationLevel.by_year: lambda x: x.strftime('%Y'),
        AggregationLevel.by_period: lambda x: x.strftime('%Y_') + period_name(x),
        AggregationLevel.by_period_weekdays: lambda x: (
            x.strftime('%Y_sunday_or_holiday_') + period_name(x)
            if (x.weekday() == 6) or calendrier.is_holiday(x)
            else (
                x.strftime('%Y_week_') + period_name(x) if x.weekday() < 5 else
                x.strftime('%Y_saturday_') + period_name(x)
            )
        ),
        AggregationLevel.by_period_weekdays_window: lambda x: (
            window_name + x.strftime('sunday_or_holiday_') + period_name(x)
            if (x.weekday() == 6) or calendrier.is_holiday(x)
            else (
                window_name + x.strftime('week_') + period_name(x)
                if x.weekday() < 5
                else (
                    window_name + x.strftime('saturday_') + period_name(x)
                )
            )
        ),
        AggregationLevel.by_year_weekdays: lambda x: (
            x.strftime('%Y_week') if x.weekday() < 5 else x.strftime('%Y_weekend')
        ),
        AggregationLevel.by_window: lambda _: window_name,
    }

    return suffix_by_agg
