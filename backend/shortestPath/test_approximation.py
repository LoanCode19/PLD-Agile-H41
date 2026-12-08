"""Compare l'approximation (plus proche voisin) à l'exact (Held-Karp).

Depuis la racine du dépôt (les écarts s'affichent même sans -s) :
    python -m pytest backend/shortestPath/test_approximation.py
"""

import itertools
import time

import pytest

from erreurs import TourneeImpossible
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
from shortestPath.shortestPathFinder import ShortestPathFinder
from shortestPath.test_shortestPathFinder import (
    CAS,
    GRAPHE,
    GROS_FICHIERS,
    HEURE_DEPART,
    PETITS_FICHIERS,
    charger_demande,
    charger_plan,
    graphe,
)


def longueur(finder: ShortestPathFinder, ordre: list[int]) -> float:
    """Distance totale (m) parcourue en suivant cet ordre."""
    D = finder._matrice_distances()
    return sum(D[a][b] for a, b in itertools.pairwise(ordre))


def chronometrer(algo):
    """(ordre renvoyé par l'algo, durée du calcul en ms)."""
    debut = time.perf_counter()
    ordre, _ = algo()
    return ordre, (time.perf_counter() - debut) * 1000


def verifier_ordre(finder: ShortestPathFinder, ordre: list[int]) -> None:
    """De l'entrepôt à l'entrepôt, chaque arrêt une seule fois, et chaque
    enlèvement (indice impair) avant sa livraison (indice suivant)."""
    assert ordre[0] == ordre[-1] == 0
    assert sorted(ordre[1:-1]) == list(range(1, len(finder.arrets)))
    for enlevement in range(1, len(finder.arrets), 2):
        assert ordre.index(enlevement) < ordre.index(enlevement + 1)


def comparer(nom: str, finder: ShortestPathFinder) -> str:
    """Vérifie l'approximation et renvoie le texte de l'écart avec l'exact."""
    ordre_exact, duree_exact = chronometrer(finder.held_karp)
    ordre_approx, duree_approx = chronometrer(finder.plus_proche_voisin)
    exact = longueur(finder, ordre_exact)
    approx = longueur(finder, ordre_approx)

    verifier_ordre(finder, ordre_approx)
    # L'approximation ne peut pas battre l'optimal (aux arrondis près).
    assert approx >= exact - 1e-6

    return (
        f"{nom} ({len(finder.livraisons)} livraisons) : "
        f"exact {exact / 1000:.2f} km en {duree_exact:.1f} ms "
        f"| approx {approx / 1000:.2f} km en {duree_approx:.2f} ms "
        f"| écart {(approx / exact - 1) * 100:+.1f} %"
    )


def afficher(texte: str, capsys) -> None:
    """Affiche le texte même sans -s (pytest cache les print par défaut)."""
    with capsys.disabled():
        print()  # pytest est en milieu de ligne
        print(texte)


@pytest.mark.parametrize("nom", CAS)
def test_ecart_petits_cas(nom, capsys):
    demande = DemandeLivraisons(1, HEURE_DEPART, CAS[nom])
    resultat = comparer(nom, ShortestPathFinder(GRAPHE, demande))
    afficher(resultat, capsys)


@pytest.mark.parametrize("plan, nom_demande", PETITS_FICHIERS + GROS_FICHIERS)
def test_ecart_fichiers(plan, nom_demande, tmp_path, capsys):
    demande = charger_demande(nom_demande, tmp_path)
    finder = ShortestPathFinder(charger_plan(plan), demande)
    afficher(comparer(nom_demande, finder), capsys)


def test_sans_livraison():
    finder = ShortestPathFinder(GRAPHE, DemandeLivraisons(1, HEURE_DEPART, ()))
    assert finder.plus_proche_voisin() == finder.held_karp()


@pytest.mark.parametrize(
    "troncons",
    [
        [(1, 2, 100), (2, 1, 100), (3, 1, 100)],  # rien ne mène à 3
        [(1, 2, 100), (2, 3, 100)],  # pas de retour à l'entrepôt
    ],
    ids=["arrêt inaccessible", "retour impossible"],
)
def test_tournee_impossible(troncons):
    demande = DemandeLivraisons(1, HEURE_DEPART, (Livraison(1, 2, 3, 0, 0),))
    with pytest.raises(TourneeImpossible):
        ShortestPathFinder(graphe(troncons), demande).plus_proche_voisin()
