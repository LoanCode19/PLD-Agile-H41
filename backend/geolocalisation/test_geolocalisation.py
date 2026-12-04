"""Tests de findClosestCorner (le géocodage est testé via l'API, dans
tests/test_api.py)."""

import os

import pytest

from geolocalisation.geolocalisation import findClosestCorner
from routeGraph.routeGraph import Node, RouteGraph

RESSOURCES = os.path.join(os.path.dirname(__file__), "..", "..", "ressources")


def test_trouve_le_noeud_le_plus_proche_dans_une_liste():
    nodes = [
        Node(1, 45.7500, 4.8500),
        Node(2, 45.7640, 4.8357),
        Node(3, 45.7800, 4.8800),
    ]
    assert findClosestCorner((45.7641, 4.8358), nodes) == 2


def test_accepte_un_dictionnaire_de_route_graph():
    g = RouteGraph()
    g.add_node(10, 45.75, 4.85)
    g.add_node(20, 45.76, 4.86)
    assert findClosestCorner((45.7501, 4.8501), g.nodes) == 10


def test_correspondance_exacte_avec_un_noeud():
    nodes = [
        Node(1, 45.75, 4.85),
        Node(2, 45.76, 4.86),
    ]
    assert findClosestCorner((45.76, 4.86), nodes) == 2


def test_prend_en_compte_la_latitude_pour_la_distance_geographique():
    # À 45° de latitude, 0.01° de latitude (~1112 m) > 0.012° de longitude (~943 m).
    # Une distance euclidienne naïve en degrés choisirait à tort le nœud 1.
    nodes = [
        Node(1, 45.01, 4.00),
        Node(2, 45.00, 4.012),
    ]
    assert findClosestCorner((45.00, 4.00), nodes) == 2


def test_liste_vide_leve_value_error():
    with pytest.raises(ValueError):
        findClosestCorner((45.75, 4.85), [])


def test_sur_petit_plan():
    g = RouteGraph()
    g.construct_from_xml(os.path.join(RESSOURCES, "petitPlan.xml"))
    noeud_cible = next(iter(g.nodes.values()))
    proche = findClosestCorner(
        (noeud_cible.latitude + 1e-6, noeud_cible.longitude - 1e-6),
        g.nodes,
    )
    assert proche == noeud_cible.id
