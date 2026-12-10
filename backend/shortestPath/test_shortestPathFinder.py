"""Tests de ShortestPathFinder.

Depuis la racine du dépôt (-s pour voir les temps affichés) :
    python -m pytest backend/shortestPath -s
"""

import functools
import itertools
import math
import re
import time
from pathlib import Path

import pytest
from erreurs import TourneeImpossible
from livraisons.parseur_livraisons import (
    DemandeLivraisons,
    Livraison,
    charger_livraisons,
)
from routeGraph.routeGraph import RouteGraph
from shortestPath.shortestPathFinder import (
    HEURE_MAX_RETOUR,
    VITESSE_LIVREUR,
    CalculTropLong,
    ShortestPathFinder,
)
from tournee.tournee import Passage, TypeArret

RESSOURCES = Path(__file__).resolve().parents[2] / "ressources"
HEURE_DEPART = 8 * 3600
LIMITE_PERF_S = 3.0


# Outils


def hms(secondes: float) -> str:
    s = round(secondes)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def graphe(troncons: list[tuple[int, int, float]]) -> RouteGraph:
    """Graphe construit à partir de (origine, destination, longueur)."""
    g = RouteGraph()
    for origine, destination, _ in troncons:
        for noeud in (origine, destination):
            if noeud not in g:
                g.add_node(noeud, 45.0, 4.0)
    for origine, destination, longueur in troncons:
        g.add_edge(origine, destination, longueur)
    return g


@functools.cache
def charger_plan(nom: str) -> RouteGraph:
    g = RouteGraph()
    g.construct_from_xml(RESSOURCES / nom)
    return g


def charger_demande(nom: str, tmp_path: Path) -> DemandeLivraisons:
    """Les fichiers fournis ont heureDepart="8:0:0", que le parseur n'accepte
    pas (il attend HH:MM) : on charge une copie avec "08:00"."""
    texte = (RESSOURCES / nom).read_text(encoding="utf-8")
    texte = re.sub(
        r'heureDepart="(\d+):(\d+):\d+"',
        lambda m: f'heureDepart="{int(m[1]):02d}:{int(m[2]):02d}"',
        texte,
    )
    copie = tmp_path / nom
    copie.write_text(texte, encoding="utf-8")
    return charger_livraisons(copie)


def ordres_valides(restants: frozenset[int], faits: tuple[int, ...] = ()):
    """Tous les ordres où chaque livraison (indice pair) suit son enlèvement."""
    if not restants:
        yield faits
        return
    for arret in restants:
        est_livraison = arret % 2 == 0
        if est_livraison and arret - 1 not in faits:
            continue
        yield from ordres_valides(restants - {arret}, faits + (arret,))


def heure_retour_force_brute(finder: ShortestPathFinder) -> float:
    """Heure de retour la plus tôt, en essayant tous les ordres valides."""
    demande = finder.demande_livraisons
    D = finder._matrice_distances()
    services = [0]
    for livraison in demande.livraisons:
        services += [livraison.duree_enlevement, livraison.duree_livraison]

    meilleure = math.inf
    for ordre in ordres_valides(frozenset(range(1, len(finder.arrets)))):
        heure = demande.heure_depart
        precedent = 0
        for arret in ordre:
            heure += D[precedent][arret] / VITESSE_LIVREUR + services[arret]
            precedent = arret
        heure += D[precedent][0] / VITESSE_LIVREUR
        meilleure = min(meilleure, heure)
    return meilleure


# Données

# Ville de 8 intersections, avec des sens uniques. Entrepôt en 1.
GRAPHE = graphe(
    [
        (1, 2, 300),
        (2, 1, 300),
        (2, 3, 200),
        (3, 4, 400),
        (4, 5, 250),
        (5, 6, 300),
        (6, 7, 150),
        (7, 8, 350),
        (8, 1, 200),
        (3, 7, 500),
        (7, 3, 500),
        (5, 1, 600),
        (4, 8, 450),
        (6, 2, 700),
    ]
)

CAS = {
    # Livraison(id, enlèvement, livraison, durée enlèvement, durée livraison)
    "une livraison": (Livraison(1, 3, 6, 60, 120),),
    "adresses partagées": (
        Livraison(1, 2, 5, 60, 120),  # livre en 5...
        Livraison(2, 5, 1, 30, 90),  # ...où on enlève, pour livrer à l'entrepôt
        Livraison(3, 1, 7, 45, 75),  # enlèvement à l'entrepôt
    ),
    "enlèvement et livraison au même endroit": (
        Livraison(1, 4, 4, 60, 120),
        Livraison(2, 6, 3, 30, 90),
    ),
    "cinq livraisons": (
        Livraison(1, 2, 7, 120, 300),
        Livraison(2, 8, 3, 60, 240),
        Livraison(3, 5, 2, 0, 600),
        Livraison(4, 6, 4, 180, 60),
        Livraison(5, 3, 8, 240, 120),
    ),
}

PETITS_FICHIERS = [
    ("petitPlan.xml", "demandePetit1.xml"),
    ("petitPlan.xml", "demandePetit2.xml"),
    ("moyenPlan.xml", "demandeMoyen3.xml"),
    ("moyenPlan.xml", "demandeMoyen5.xml"),
]
GROS_FICHIERS = [
    ("grandPlan.xml", "demandeGrand7.xml"),
    ("grandPlan.xml", "demandeGrand9.xml"),
    ("grandPlan.xml", "myDeliverRequest.xml"),
]


# Tests


@pytest.mark.parametrize("livraisons", CAS.values(), ids=CAS.keys())
def test_held_karp_contre_force_brute(livraisons):
    finder = ShortestPathFinder(GRAPHE, DemandeLivraisons(1, HEURE_DEPART, livraisons))

    debut = time.perf_counter()
    _, horaires = finder.held_karp()
    duree_hk = time.perf_counter() - debut

    debut = time.perf_counter()
    attendu = heure_retour_force_brute(finder)
    duree_fb = time.perf_counter() - debut

    print(
        f"\n{len(livraisons)} livraison(s) : retour {hms(horaires[-1][0])} "
        f"| held-karp {duree_hk * 1000:.1f} ms | force brute {duree_fb * 1000:.1f} ms"
    )
    assert horaires[-1][0] == pytest.approx(attendu)


@pytest.mark.parametrize("plan, nom_demande", PETITS_FICHIERS)
def test_petits_fichiers_contre_force_brute(plan, nom_demande, tmp_path):
    finder = ShortestPathFinder(
        charger_plan(plan), charger_demande(nom_demande, tmp_path)
    )
    tournee = finder.calculer_tournee()
    attendu = heure_retour_force_brute(finder)
    print(
        f"\n{nom_demande} : retour {hms(tournee.heure_retour)} (attendu {hms(attendu)})"
    )
    assert tournee.heure_retour == pytest.approx(attendu)


@pytest.mark.parametrize("plan, nom_demande", GROS_FICHIERS)
def test_perf_gros_fichiers(plan, nom_demande, tmp_path):
    g = charger_plan(plan)
    demande = charger_demande(nom_demande, tmp_path)

    debut = time.perf_counter()
    tournee = ShortestPathFinder(g, demande).calculer_tournee()
    duree = time.perf_counter() - debut

    print(
        f"\n{nom_demande} : retour {hms(tournee.heure_retour)} | calcul {duree:.2f} s"
    )
    assert tournee.chemin[-1].adresse == demande.adresse_entrepot
    assert duree < LIMITE_PERF_S


@pytest.mark.lent
def test_limite_douze_livraisons(tmp_path):
    """demandeGrand12Lent.xml (fourni) : limite de Held-Karp, dont le temps
    croît de façon exponentielle (9 livraisons ~5 s, 11 ~1 min). Pas de
    limite de temps : on vérifie que le résultat reste correct et on affiche
    la durée (~10 s). Lancé avec le reste de la suite ; seul :
    pytest -m lent -s, ou l'exclure avec : pytest -m "not lent"
    """
    demande = charger_demande("demandeGrand12Lent.xml", tmp_path)

    debut = time.perf_counter()
    tournee = ShortestPathFinder(charger_plan("grandPlan.xml"), demande).calculer_tournee()
    duree = time.perf_counter() - debut

    print(f"\ndemandeGrand12Lent.xml : retour {hms(tournee.heure_retour)} | calcul {duree:.1f} s")
    arrets = tournee.arrets
    assert arrets[0].adresse == arrets[-1].adresse == demande.adresse_entrepot
    assert len(arrets) == 2 * len(demande.livraisons) + 2
    for livraison in demande.livraisons:  # enlevée avant d'être livrée
        types = [a.type for a in arrets if a.livraison == livraison]
        assert types == [TypeArret.ENLEVEMENT, TypeArret.LIVRAISON]


def test_arret_inaccessible():
    g = graphe([(1, 2, 100), (2, 1, 100)])
    g.add_node(3, 45.0, 4.0)  # aucun tronçon n'y mène
    demande = DemandeLivraisons(1, HEURE_DEPART, (Livraison(1, 2, 3, 0, 0),))
    with pytest.raises(TourneeImpossible):
        ShortestPathFinder(g, demande).calculer_tournee()


def suit_les_troncons(graph: RouteGraph, chemin: list[Passage]) -> bool:
    """Chaque passage est relié au suivant par un tronçon (ou c'est le même
    nœud, quand deux arrêts consécutifs sont à la même adresse)."""
    for passage, suivant in itertools.pairwise(chemin):
        if passage.adresse == suivant.adresse:
            continue
        destinations = {t.destination for t in graph.get_connections(passage.adresse)}
        if suivant.adresse not in destinations:
            return False
    return True


@pytest.mark.parametrize("livraisons", CAS.values(), ids=CAS.keys())
def test_calculer_tournee(livraisons):
    finder = ShortestPathFinder(GRAPHE, DemandeLivraisons(1, HEURE_DEPART, livraisons))
    tournee = finder.calculer_tournee()

    arrets = tournee.arrets
    assert arrets[0].type == TypeArret.ENTREPOT
    assert arrets[-1].type == TypeArret.ENTREPOT
    assert len(arrets) == 2 * len(livraisons) + 2
    for livraison in livraisons:  # enlevée avant d'être livrée
        types = [arret.type for arret in arrets if arret.livraison == livraison]
        assert types == [TypeArret.ENLEVEMENT, TypeArret.LIVRAISON]

    passages = [p for p in tournee.chemin if not p.est_arret]
    assert all(p.heure_arrivee is None and p.livraison is None for p in passages)
    assert suit_les_troncons(GRAPHE, tournee.chemin)

    assert tournee.heure_retour == pytest.approx(heure_retour_force_brute(finder))
    assert not tournee.depasse_heure_max


def test_calculer_tournee_sans_livraison():
    tournee = ShortestPathFinder(
        GRAPHE, DemandeLivraisons(1, HEURE_DEPART, ())
    ).calculer_tournee()
    assert [(p.adresse, p.type) for p in tournee.chemin] == [
        (1, TypeArret.ENTREPOT),
        (1, TypeArret.ENTREPOT),
    ]
    assert tournee.heure_retour == HEURE_DEPART


def test_calculer_tournee_signale_le_depassement_sans_lever():
    trop_long = HEURE_MAX_RETOUR - HEURE_DEPART + 1  # rien que sur place
    demande = DemandeLivraisons(1, HEURE_DEPART, (Livraison(1, 3, 6, 0, trop_long),))
    tournee = ShortestPathFinder(GRAPHE, demande).calculer_tournee()
    assert tournee.depasse_heure_max
    assert tournee.heure_retour > HEURE_MAX_RETOUR


def test_fichier_depassement_renvoie_la_tournee_avec_alerte(tmp_path):
    """demandeGrand9Depassement.xml (fourni) : impossible de rentrer avant
    13h. La tournée doit quand même être calculée, avec l'alerte levée."""
    demande = charger_demande("demandeGrand9Depassement.xml", tmp_path)
    tournee = ShortestPathFinder(charger_plan("grandPlan.xml"), demande).calculer_tournee()

    print(f"\ndemandeGrand9Depassement.xml : retour {hms(tournee.heure_retour)}")
    assert tournee.depasse_heure_max
    assert tournee.heure_retour > HEURE_MAX_RETOUR
    arrets = tournee.arrets
    assert arrets[0].adresse == arrets[-1].adresse == demande.adresse_entrepot
    assert len(arrets) == 2 * len(demande.livraisons) + 2
# Limite de temps de Held-Karp


def test_held_karp_leve_calcul_trop_long_si_echeance_depassee():
    demande = DemandeLivraisons(1, HEURE_DEPART, CAS["cinq livraisons"])
    finder = ShortestPathFinder(GRAPHE, demande)
    with pytest.raises(CalculTropLong):
        finder.held_karp(echeance=time.monotonic() - 1)


def test_held_karp_sans_echeance_inchange():
    demande = DemandeLivraisons(1, HEURE_DEPART, CAS["cinq livraisons"])
    finder = ShortestPathFinder(GRAPHE, demande)
    _, horaires = finder.held_karp(echeance=None)
    assert horaires[-1][0] == pytest.approx(heure_retour_force_brute(finder))


def test_calculer_tournee_garde_l_approximation_si_trop_long(tmp_path):
    # myDeliverRequest : le plus proche voisin y est ~30 % plus long que
    # l'optimum, on voit donc bien quel résultat a été gardé.
    finder = ShortestPathFinder(
        charger_plan("grandPlan.xml"), charger_demande("myDeliverRequest.xml", tmp_path)
    )
    _, horaires_approx = finder.plus_proche_voisin()
    _, horaires_exact = finder.held_karp()
    assert horaires_approx[-1][0] > horaires_exact[-1][0]

    tournee = finder.calculer_tournee(delai=0)

    assert tournee.heure_retour == pytest.approx(horaires_approx[-1][0])
    assert tournee.arrets[0].type == TypeArret.ENTREPOT
    assert tournee.arrets[-1].type == TypeArret.ENTREPOT
    assert suit_les_troncons(finder.graph, tournee.chemin)


def test_calculer_tournee_s_arrete_au_bout_du_delai(tmp_path):
    # 12 livraisons : Held-Karp complet prend ~1 min (cf. benchmarks).
    finder = ShortestPathFinder(
        charger_plan("grandPlan.xml"), charger_demande("demandeGrand12Lent.xml", tmp_path)
    )
    delai = 0.5

    debut = time.perf_counter()
    tournee = finder.calculer_tournee(delai=delai)
    duree = time.perf_counter() - debut

    print(f"\nGrand12Lent, délai {delai} s : rendu en {duree:.2f} s")
    assert duree < delai + 0.5  # marge pour le plus proche voisin et le chemin
    assert len(tournee.arrets) == 2 * len(finder.livraisons) + 2
