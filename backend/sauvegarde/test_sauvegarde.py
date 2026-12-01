"""Tests de la sauvegarde d'une planification (export / import XML)."""

import pytest

from coursier.coursier import Coursier
from erreurs import AdressesInconnues, FichierSauvegardeInvalide, LivraisonsNonChargees
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
from planification.planification import Planification
from routeGraph.routeGraph import RouteGraph
from sauvegarde import sauvegarde


def carte() -> RouteGraph:
    """Triangle 1-2-3, double sens, 100 m par tronçon."""
    g = RouteGraph()
    for noeud in (1, 2, 3):
        g.add_node(noeud, 45.0, 4.0)
    for a, b in ((1, 2), (2, 3), (3, 1)):
        g.add_edge(a, b, 100, "Rue A")
        g.add_edge(b, a, 100, "Rue A")
    return g


def planification() -> Planification:
    """Entrepôt en 1 à 8h, deux livraisons ; Marie a la livraison 2."""
    p = Planification(carte())
    p.demande = DemandeLivraisons(1, 8 * 3600, [
        Livraison(1, 2, 3, 60, 120),
        Livraison(2, 3, 2, 0, 30),
    ])
    p.coursiers[1] = Coursier(1, "Dupont", "Marie", [p.demande.livraisons[1]])
    p.coursiers[4] = Coursier(4, "Durand", "Paul")
    return p


def xml(coursiers: str = "", reseau: str | None = None) -> bytes:
    """Une sauvegarde à la main : la carte triangle, une livraison de 2 à 3."""
    if reseau is None:
        reseau = (
            '<noeud id="1" latitude="45" longitude="4"/>'
            '<noeud id="2" latitude="45" longitude="4"/>'
            '<noeud id="3" latitude="45" longitude="4"/>'
        )
    return (
        f"<planification><reseau>{reseau}</reseau>"
        '<demandeDeLivraisons><entrepot adresse="1" heureDepart="8:0:0"/>'
        '<livraison adresseEnlevement="2" adresseLivraison="3"'
        ' dureeEnlevement="60" dureeLivraison="60"/></demandeDeLivraisons>'
        f"<coursiers>{coursiers}</coursiers></planification>"
    ).encode()


def test_aller_retour_garde_tout_sauf_les_tournees():
    p = planification()
    p.calculer_tournee(1)

    q = sauvegarde.importer(sauvegarde.exporter(p))

    assert q.carte.nodes == p.carte.nodes
    assert q.carte.adjacency == p.carte.adjacency
    assert q.demande == p.demande
    assert [(c.id, c.nom, c.prenom) for c in q.coursiers.values()] == [
        (1, "Dupont", "Marie"), (4, "Durand", "Paul")]
    assert q.coursiers[1].livraisons == [p.demande.livraisons[1]]
    assert q.coursiers[1].tournee is None  # à recalculer après l'import


def test_exporter_sans_demande():
    with pytest.raises(LivraisonsNonChargees):
        sauvegarde.exporter(Planification(carte()))


def test_importer_sans_coursier():
    p = sauvegarde.importer(xml())
    assert p.coursiers == {}
    assert len(p.demande.livraisons) == 1


def test_importer_pas_du_xml():
    with pytest.raises(FichierSauvegardeInvalide, match="XML mal formé"):
        sauvegarde.importer(b"pas du xml")


def test_importer_un_fichier_de_plan():
    with pytest.raises(FichierSauvegardeInvalide, match="planification"):
        sauvegarde.importer(b'<reseau><noeud id="1" latitude="45" longitude="4"/></reseau>')


def test_importer_carte_invalide():
    with pytest.raises(FichierSauvegardeInvalide, match="^Carte : "):
        sauvegarde.importer(xml(reseau=""))


def test_importer_adresse_hors_carte():
    sans_noeud_3 = '<noeud id="1" latitude="45" longitude="4"/><noeud id="2" latitude="45" longitude="4"/>'
    with pytest.raises(AdressesInconnues):
        sauvegarde.importer(xml(reseau=sans_noeud_3))


def test_importer_livraison_inexistante():
    coursier = '<coursier id="1" prenom="Marie" nom="Dupont"><livraison numero="2"/></coursier>'
    with pytest.raises(FichierSauvegardeInvalide, match="n°2 inexistante"):
        sauvegarde.importer(xml(coursier))


def test_importer_id_coursier_en_double():
    coursier = '<coursier id="1" prenom="Marie" nom="Dupont"/>'
    with pytest.raises(FichierSauvegardeInvalide, match="en double"):
        sauvegarde.importer(xml(coursier * 2))
