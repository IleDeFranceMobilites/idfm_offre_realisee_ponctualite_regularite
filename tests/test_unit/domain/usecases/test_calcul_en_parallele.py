from datetime import date

import pandas as pd

from offre_realisee.config.input_config import InputColumns
from offre_realisee.domain.usecases.calcul_en_parallele import (
    calcule_par_lots_de_lignes, repartis_lignes_en_lots, traite_plage_de_dates)


def offre_realisee_avec_lignes(nombre_passages_par_ligne: dict[str, int]) -> pd.DataFrame:
    lignes = [ligne for ligne, nombre in nombre_passages_par_ligne.items() for _ in range(nombre)]
    return pd.DataFrame({InputColumns.ligne: lignes})


def test_repartis_lignes_en_lots_equilibre_les_lots_sans_couper_une_ligne():
    # Given
    nombre_passages_par_ligne = {'A': 6, 'B': 5, 'C': 3, 'D': 2, 'E': 1}
    df = offre_realisee_avec_lignes(nombre_passages_par_ligne)

    # When
    lots = repartis_lignes_en_lots(df, nombre_lots=2)

    # Assert
    lignes_des_lots = [ligne for lot in lots for ligne in lot]
    assert sorted(lignes_des_lots) == sorted(nombre_passages_par_ligne)

    taille_des_lots = sorted(sum(nombre_passages_par_ligne[ligne] for ligne in lot) for lot in lots)
    assert taille_des_lots == [8, 9]


def test_repartis_lignes_en_lots_ne_cree_pas_de_lot_vide():
    # Given
    df = offre_realisee_avec_lignes({'A': 2, 'B': 1})

    # When
    lots = repartis_lignes_en_lots(df, nombre_lots=5)

    # Assert
    assert sorted(sorted(lot) for lot in lots) == [['A'], ['B']]


def deux_resultats_par_ligne(df: pd.DataFrame) -> pd.DataFrame:
    lignes = df[InputColumns.ligne].unique()
    return pd.DataFrame({
        InputColumns.ligne: [ligne for ligne in lignes for _ in range(2)],
        'SENS': ['retour', 'aller'] * len(lignes),
    })


def test_calcule_par_lots_de_lignes_garde_l_ordre_des_resultats_d_une_meme_ligne():
    # Given : assez de lignes pour qu'un tri non stable puisse inverser des résultats de même ligne
    df = offre_realisee_avec_lignes({f'L{numero:02d}': numero % 3 + 1 for numero in range(40)})

    # When
    result = calcule_par_lots_de_lignes(df, deux_resultats_par_ligne, n_thread=4)

    # Assert
    pd.testing.assert_frame_equal(result, deux_resultats_par_ligne(df))


def ne_calcule_aucune_stat(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame()


def test_calcule_par_lots_de_lignes_sans_aucune_stat_renvoie_un_resultat_vide():
    # Given : par exemple, la régularité d'un jour sans aucune ligne en haute fréquence
    df = offre_realisee_avec_lignes({'A': 2, 'B': 1})

    # When
    result = calcule_par_lots_de_lignes(df, ne_calcule_aucune_stat, n_thread=2)

    # Assert
    assert result.empty


def enregistre_le_nombre_de_processus_par_jour(dossier):
    """Crée une fonction de traitement qui note, dans un fichier par jour, le n_thread qu'elle a reçu.

    Un fichier est nécessaire : quand les jours sont répartis entre processus, l'appel a lieu dans un autre processus.
    """
    def traite_jour(date: date, n_thread: int) -> None:
        (dossier / date.strftime('%Y-%m-%d')).write_text(str(n_thread))

    return traite_jour


def test_traite_plage_de_dates_repartit_les_jours_quand_il_y_en_a_autant_que_de_processus(tmp_path):
    # Given
    traite_jour = enregistre_le_nombre_de_processus_par_jour(tmp_path)

    # When
    traite_plage_de_dates(traite_jour, (date(2023, 9, 27), date(2023, 9, 28)), n_thread=2)

    # Assert
    assert {fichier.name: fichier.read_text() for fichier in tmp_path.iterdir()} == {
        '2023-09-27': '1', '2023-09-28': '1'}


def test_traite_plage_de_dates_repartit_les_lignes_quand_il_y_a_moins_de_jours_que_de_processus(tmp_path):
    # Given
    traite_jour = enregistre_le_nombre_de_processus_par_jour(tmp_path)

    # When
    traite_plage_de_dates(traite_jour, (date(2023, 9, 27), date(2023, 9, 28)), n_thread=4)

    # Assert
    assert {fichier.name: fichier.read_text() for fichier in tmp_path.iterdir()} == {
        '2023-09-27': '4', '2023-09-28': '4'}
