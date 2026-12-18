import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from offre_realisee.config.offre_realisee_config import MesurePonctualite, FrequenceType, ComplianceType
from offre_realisee.domain.entities.ponctualite.compliance_score import score
from offre_realisee.domain.entities.ponctualite.pandas_datetime_series_to_unix_timestamp_seconds import (
    pandas_datetime_series_to_unix_timestamp_seconds)
from numpy import set_printoptions

set_printoptions(suppress=True)


def process_stop_ponctualite(df_by_stop: pd.DataFrame) -> pd.DataFrame:
    """Traitement des données par arrêt et ajout des scores de conformité.

    Cette fonction prend un DataFrame avec des données de ponctualité par arrêt et optimise les attributions de temps
    réelle/théorique pour minimiser les pénalités. Elle retourne un DataFrame incluant les scores de conformité, le
    lien théorique réelle et gère les passages aberrants en les marquant comme non attribués.

    Parameters
    ----------
    df_by_stop : DataFrame
        DataFrame contenant les données par arrêt.

    Returns
    -------
    df_by_stop :  DataFrame
        DataFrame contenant l'agencement optimal des valeurs théoriques/réelles ainsi que le score de conformité
        associé.
    """
    return process_stops_ponctualite(df_by_stop, [len(df_by_stop)])


def process_stops_ponctualite(df: pd.DataFrame, tailles_arrets: list[int]) -> pd.DataFrame:
    """Équivalent de process_stop_ponctualite appliqué à plusieurs arrêts d'un coup.

    Les calculs par arrêt sont faits sur des tableaux numpy et un seul DataFrame est construit à la fin,
    le coût des opérations pandas répétées à chaque arrêt étant prépondérant.

    Parameters
    ----------
    df : DataFrame
        DataFrame contenant les lignes de chaque arrêt de manière contiguë, avec la colonne de fréquence.
    tailles_arrets : list[int]
        Nombre de lignes de chaque arrêt, dans l'ordre du DataFrame.

    Returns
    -------
    df : DataFrame
        Passages théoriques de chaque arrêt, triés par heure théorique, avec heure réelle assignée, score et
        marqueur de premier passage.
    """
    heure_theorique_col = df[MesurePonctualite.heure_theorique]
    heure_reelle_col = df[MesurePonctualite.heure_reelle]

    # Extraction unique des colonnes en tableaux numpy, découpés ensuite arrêt par arrêt
    heures_theoriques = heure_theorique_col.values
    heures_reelles = heure_reelle_col.values
    theorique_renseignee = heure_theorique_col.notna().to_numpy()
    theorique_secondes = pandas_datetime_series_to_unix_timestamp_seconds(heure_theorique_col).to_numpy(dtype=float)
    reelle_secondes = pandas_datetime_series_to_unix_timestamp_seconds(heure_reelle_col).to_numpy(dtype=float)
    is_terminus = df[MesurePonctualite.is_terminus].to_numpy()
    mask_hf = (df[MesurePonctualite.frequence] == FrequenceType.haute_frequence).to_numpy()

    # Un élément par arrêt. Le tableau vide initial permet la concaténation même sans aucun arrêt.
    aucune_position = np.empty(0, dtype=int)
    positions_theoriques_par_arret = [aucune_position]
    positions_reelles_par_arret = [aucune_position]
    resultats_par_arret = [np.empty(0)]
    positions_premiers_passages = []

    debut_arret, nb_passages = 0, 0
    for taille_arret in tailles_arrets:
        fin_arret = debut_arret + taille_arret

        # Passages théoriques de l'arrêt, triés par heure théorique.
        # Même tri (quicksort, non stable) que DataFrame.sort_values : l'ordre départage les ex aequo
        positions_theoriques = debut_arret + np.flatnonzero(theorique_renseignee[debut_arret:fin_arret])
        ordre_horaire = np.argsort(heures_theoriques[positions_theoriques], kind='quicksort')
        positions_theoriques = positions_theoriques[ordre_horaire]

        resultat, indices_reelles = _assigne_heures_reelles(
            reelle_secondes=reelle_secondes[debut_arret:fin_arret],
            theorique_secondes=theorique_secondes[positions_theoriques],
            is_terminus=is_terminus[positions_theoriques],
            mask_hf=mask_hf[positions_theoriques],
        )
        positions_reelles = debut_arret + indices_reelles

        # Premier passage assigné de l'arrêt (cf. set_est_premier_passage)
        passages_assignes = np.flatnonzero(resultat != ComplianceType.situation_inacceptable_absence)
        if len(passages_assignes):
            premier = np.argmin(heures_reelles[positions_reelles[passages_assignes]])
            positions_premiers_passages.append(nb_passages + passages_assignes[premier])

        positions_theoriques_par_arret.append(positions_theoriques)
        positions_reelles_par_arret.append(positions_reelles)
        resultats_par_arret.append(resultat)

        debut_arret = fin_arret
        nb_passages += len(positions_theoriques)

    # Construction d'un seul DataFrame pour tous les arrêts
    positions_theoriques = np.concatenate(positions_theoriques_par_arret)
    positions_reelles = np.concatenate(positions_reelles_par_arret)
    resultat = np.concatenate(resultats_par_arret)

    # Les passages aberrants sont des passages non assignés
    heures_reelles_assignees = heure_reelle_col.iloc[positions_reelles].reset_index(drop=True)
    heures_reelles_assignees[resultat == ComplianceType.situation_inacceptable_absence] = pd.NaT

    est_premier_passage = np.zeros(nb_passages, dtype=bool)
    est_premier_passage[np.array(positions_premiers_passages, dtype=int)] = True

    df_resultat = df.iloc[positions_theoriques].reset_index(drop=True)
    df_resultat[MesurePonctualite.resultat] = resultat
    df_resultat[MesurePonctualite.heure_reelle] = heures_reelles_assignees
    df_resultat[MesurePonctualite.est_premier_passage] = est_premier_passage

    return df_resultat


def _assigne_heures_reelles(reelle_secondes: np.ndarray, theorique_secondes: np.ndarray,
                            is_terminus: np.ndarray, mask_hf: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Assigne à chaque passage théorique d'un arrêt l'heure réelle qui minimise les pénalités.

    Parameters
    ----------
    reelle_secondes : ndarray
        Heures réelles de toutes les lignes de l'arrêt, valeurs manquantes comprises.
    theorique_secondes : ndarray
        Heures théoriques de l'arrêt, triées et sans valeurs manquantes.
    is_terminus : ndarray
        Indicateur de terminus de chaque passage théorique.
    mask_hf : ndarray
        Indicateur de haute fréquence de chaque passage théorique.

    Returns
    -------
    resultat : ndarray
        Score de conformité de chaque passage théorique.
    indices_reelles : ndarray
        Indice, dans reelle_secondes, de la ligne assignée à chaque passage théorique.
    """
    intervalle_suivant = np.full(len(theorique_secondes), np.nan)
    intervalle_suivant[:-1] = theorique_secondes[1:] - theorique_secondes[:-1]

    # Calcul de la pénalité associée à chaque paires théorique/réelle possible
    cost_matrix = _matrice_scores(reelle_secondes, theorique_secondes, intervalle_suivant, is_terminus, mask_hf)

    # Calcul de la meilleur combinaison possible minimisant les pénalités reçues
    reelle_indices, theorique_indices = linear_sum_assignment(cost_matrix, maximize=True)

    # Il y a au moins autant de lignes réelles que de passages théoriques : tous les passages sont assignés
    resultat = np.full(len(theorique_secondes), np.nan)
    resultat[theorique_indices] = cost_matrix[reelle_indices, theorique_indices]
    indices_reelles = np.empty(len(theorique_secondes), dtype=int)
    indices_reelles[theorique_indices] = reelle_indices

    return resultat, indices_reelles


def set_est_premier_passage(df_by_stop: pd.DataFrame) -> pd.DataFrame:
    """Marque, pour un arrêt, le premier passage réel assigné de la période analysée via EST_PREMIER_PASSAGE.

    À la différence de la régularité, ce premier passage n'a pas besoin d'être forcé "conforme" : son score de
    ponctualité (écart réel/théorique) reste valide même sans passage antérieur. EST_PREMIER_PASSAGE sert uniquement
    à l'exclure du nombre de mesures réelles (cf. NOMBRE_MESURES_REELLES), par cohérence avec la régularité.

    Parameters
    ----------
    df_by_stop : DataFrame
        DataFrame contenant les données par arrêt, avec les heures réelles assignées (NaT si non assigné).

    Returns
    -------
    df_by_stop : DataFrame
        DataFrame avec la colonne EST_PREMIER_PASSAGE ajoutée.
    """
    df_by_stop[MesurePonctualite.est_premier_passage] = False

    assigned_mask = df_by_stop[MesurePonctualite.heure_reelle].notna()
    if assigned_mask.any():
        first_record_idx = df_by_stop.loc[assigned_mask, MesurePonctualite.heure_reelle].idxmin()
        df_by_stop.loc[first_record_idx, MesurePonctualite.est_premier_passage] = True

    return df_by_stop


def compute_cost_matrix(df_by_stop: pd.DataFrame, heure_reelle_col: pd.Series) -> np.ndarray:
    """Traite les données de ponctualité par arrêts et génère le scores de conformité.

    Parameters
    ----------
    df_by_stop : DataFrame
        DataFrame contenant les données de ponctualité par arrêt.
    heure_reelle_col : pd.Series
        Série contenant les heures réelles des passages.

    Returns
    -------
    matrix : ndarray
        Matrice contenant les scores de conformité:
        - ComplianceType.compliant_delay (1).
        - ComplianceType.compliant_advance(0.9999999)
        - ComplianceType.semi_compliant (0.75 en haute frequence, 0.5 en basse frequence).
        - ComplianceType.not_compliant (0.25 en haute frequence, 0 en basse frequence).
        - ComplianceType.situation_inacceptable_retard (-1000000): En retard.
        - ComplianceType.situation_inacceptable_avance (-999900): En avance.
        - ComplianceType.situation_inacceptable_absence (-999000): Pas de données.
    """
    return _matrice_scores(
        pandas_datetime_series_to_unix_timestamp_seconds(heure_reelle_col).to_numpy(),
        pandas_datetime_series_to_unix_timestamp_seconds(df_by_stop[MesurePonctualite.heure_theorique]).to_numpy(),
        df_by_stop[MesurePonctualite.difference_theorique].to_numpy(),
        df_by_stop[MesurePonctualite.is_terminus].to_numpy(),
        (df_by_stop[MesurePonctualite.frequence] == FrequenceType.haute_frequence).to_numpy(),
    )


def _matrice_scores(reelle_secondes: np.ndarray, theorique_secondes: np.ndarray,
                    next_theorique_interval: np.ndarray, is_terminus: np.ndarray, mask_hf: np.ndarray) -> np.ndarray:
    """Matrice des scores (heures réelles x heures théoriques) à partir de tableaux numpy.

    next_theorique_interval contient l'intervalle avec le passage théorique suivant (NaN pour le dernier).
    """
    matrix_timedelta = np.subtract.outer(reelle_secondes, theorique_secondes).T
    matrix = np.full(matrix_timedelta.shape, np.nan)

    # Le score est calculé par blocs de passages de même fréquence
    for freq, mask in ((FrequenceType.haute_frequence, mask_hf), (FrequenceType.basse_frequence, ~mask_hf)):
        if not mask.any():
            continue

        matrix[mask] = score(
            freq=freq,
            matrix=matrix_timedelta[mask],
            is_terminus=is_terminus[mask],
            next_theorique_interval=next_theorique_interval[mask, None]
        )

    return matrix.T
