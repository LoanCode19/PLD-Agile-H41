"""Tests de la répartition automatique des livraisons.

Depuis la racine du dépôt :
    python -m pytest backend/AutoAssign
"""

import itertools
import random

import pytest

from AutoAssign.autoAssign import (
    Charge,
    _duree_avec,
    _inserer,
    _meilleure_insertion,
    repartir,
)
from coursier.coursier import Coursier
from erreurs import TourneeImpossible
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
from shortestPath.shortestPathFinder import ShortestPathFinder
from shortestPath.test_shortestPathFinder import CAS, GRAPHE, HEURE_DEPART, graphe


def longueur(ordre, D):
    return sum(D[a][b] for a, b in itertools.pairwise(ordre))


def test_charge_de_depart():
    charge = Charge()
    assert (charge.ordre, charge.duree) == ([0, 0], 0)
    charge.ordre.insert(1, 5)
    assert Charge().ordre == [0, 0]  # la liste n'est pas partagée


def test_insertion_sur_une_ligne():
    positions = [0, 2, 6, 5, 1]  # entrepôt, enlèvement A, livraison A, idem B
    D = [[abs(x - y) for y in positions] for x in positions]
    assert _meilleure_insertion([0, 0], 1, 2, D) == (12, 0, 0)
    assert _meilleure_insertion([0, 3, 4, 0], 1, 2, D) == (2, 0, 0)


@pytest.mark.parametrize("graine", range(20))
def test_insertion_contre_force_brute(graine):
    """Distances asymétriques (sens uniques) : on compare aux longueurs
    réelles de toutes les insertions possibles."""
    alea = random.Random(graine)
    D = [[0 if a == b else alea.randint(1, 100) for b in range(7)] for a in range(7)]
    ordre = [0, 3, 5, 4, 6, 0]

    detour, i, j = _meilleure_insertion(ordre, 1, 2, D)

    def inserer(i, j):
        return ordre[: i + 1] + [1] + ordre[i + 1 : j + 1] + [2] + ordre[j + 1 :]

    trous = range(len(ordre) - 1)
    attendu = min(
        longueur(inserer(x, y), D)
        for x, y in itertools.combinations_with_replacement(trous, 2)
    )
    assert longueur(inserer(i, j), D) == attendu
    assert longueur(ordre, D) + detour == attendu


@pytest.mark.parametrize("livraisons", CAS.values(), ids=CAS.keys())
def test_inserer(livraisons):
    """Après chaque ajout, l'ordre est valide et la durée est celle que
    donnent les horaires de ShortestPathFinder pour cet ordre."""
    finder = ShortestPathFinder(GRAPHE, DemandeLivraisons(1, HEURE_DEPART, livraisons))
    D = finder._matrice_distances()
    charge = Charge()
    for k in range(len(livraisons)):
        _inserer(charge, k, finder, D)

        assert charge.ordre[0] == charge.ordre[-1] == 0
        assert sorted(charge.ordre[1:-1]) == list(range(1, 2 * k + 3))
        for enlevement in range(1, 2 * k + 3, 2):
            assert charge.ordre.index(enlevement) < charge.ordre.index(enlevement + 1)
        heure_retour = finder._horaires(charge.ordre, D)[-1][0]
        assert charge.duree == pytest.approx(heure_retour - HEURE_DEPART)


@pytest.mark.parametrize("livraisons", CAS.values(), ids=CAS.keys())
def test_duree_avec(livraisons):
    """Annonce la durée qu'on obtient en insérant, sans modifier la charge."""
    finder = ShortestPathFinder(GRAPHE, DemandeLivraisons(1, HEURE_DEPART, livraisons))
    D = finder._matrice_distances()
    charge = Charge()
    for k in range(len(livraisons)):
        avant = Charge(list(charge.ordre), charge.duree)
        duree = _duree_avec(charge, k, finder, D)
        assert charge == avant

        _inserer(charge, k, finder, D)
        assert charge.duree == pytest.approx(duree)


# Rue droite à double sens : le nœud 100 + x est à la position x, l'entrepôt
# en 100. Une unité = 250 m, soit 1 min à 15 km/h.
RUE = graphe(
    [
        troncon
        for x in range(90, 110)
        for troncon in ((x, x + 1, 250), (x + 1, x, 250))
    ]
)
D_ = Livraison(1, 99, 96, 60, 60)  # 10 min seule
C = Livraison(2, 104, 106, 60, 60)  # 14 min seule
B = Livraison(3, 97, 92, 60, 60)  # 18 min seule
A = Livraison(4, 102, 110, 60, 60)  # 22 min seule
DEMANDE_RUE = DemandeLivraisons(100, HEURE_DEPART, [D_, C, B, A])


def test_repartir_de_zero():
    coursiers = [Coursier(id=1), Coursier(id=2)]
    assert repartir(RUE, DEMANDE_RUE, coursiers) == {1: [A, C], 2: [B, D_]}
    assert all(coursier.livraisons == [] for coursier in coursiers)  # pas modifiés


def test_repartir_tient_compte_des_livraisons_deja_assignees():
    """C et D sont sur le chemin du coursier 1, mais il est déjà très chargé."""
    coursiers = [Coursier(id=1, livraisons=[A, B]), Coursier(id=2)]
    assert repartir(RUE, DEMANDE_RUE, coursiers) == {1: [], 2: [C, D_]}
    assert coursiers[0].livraisons == [A, B]


def test_repartir_tout_est_deja_assigne():
    coursiers = [Coursier(id=1, livraisons=[A, B, C, D_]), Coursier(id=2)]
    assert repartir(RUE, DEMANDE_RUE, coursiers) == {1: [], 2: []}


def test_repartir_sans_coursier():
    assert repartir(RUE, DEMANDE_RUE, []) == {}


def test_repartir_arret_inaccessible():
    g = graphe([(1, 2, 100), (2, 1, 100), (3, 1, 100)])  # rien ne mène à 3
    demande = DemandeLivraisons(1, HEURE_DEPART, [Livraison(1, 2, 3, 0, 0)])
    with pytest.raises(TourneeImpossible):
        repartir(g, demande, [Coursier(id=1)])
