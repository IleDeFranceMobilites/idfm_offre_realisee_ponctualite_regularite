import pandas as pd

from offre_realisee.config.offre_realisee_config import Mesure


def aggregate_df(df_all_mesure: pd.DataFrame, mesure: Mesure) -> pd.DataFrame:
    """Agrège les mesures de la qualité de service.

    Cette fonction prend un DataFrame de toutes les mesures quotidiennes de qualité de service et agrège ces mesures par
    lignes. Les colonnes sommées sont celles listées dans mesure.columns_to_sum : le nombre théorique, le nombre réel,
    le nombre de non passages aux arrêts, le score de conformité et les types de situations inacceptables (ainsi que le
    nombre de passages semi conformes et non conformes pour la régularité). De plus, elle calcule le taux de conformité
    et le taux d'absence de données.

    Parameters
    ----------
    df_all_mesure : pd.DataFrame
        DataFrame contenant les mesures quotidiennes de qualité de service.
    mesure : Mesure
        Objet Mesure spécifiant les colonnes à agréger.

    Returns
    -------
    pd.DataFrame: DataFrame agrégé des mesures de qualité de service.
    """
    df_aggregated = df_all_mesure.groupby(mesure.ligne, observed=True)[mesure.columns_to_sum].sum()

    nombre_theorique = df_aggregated[mesure.nombre_theorique]
    df_aggregated[mesure.taux_de_conformite] = round(
        df_aggregated[mesure.score_de_conformite] / nombre_theorique * 100, 2
    )
    df_aggregated[mesure.taux_absence_de_donnees] = round(
        (nombre_theorique - df_aggregated[mesure.nombre_reel]) / nombre_theorique * 100, 2
    )

    return df_aggregated.reset_index()
