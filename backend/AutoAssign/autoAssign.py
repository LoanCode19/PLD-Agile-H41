import math
from dataclasses import dataclass, field

from coursier.coursier import Coursier
from erreurs import TourneeImpossible
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
from routeGraph.routeGraph import RouteGraph
from shortestPath.shortestPathFinder import VITESSE_LIVREUR, ShortestPathFinder


@dataclass
class Charge:
    """Tournée provisoire d'un coursier pendant la répartition.

    Attributes:
        ordre: indices d'arrêts (ceux de ShortestPathFinder.arrets), de
            l'entrepôt à l'entrepôt. Sert seulement à estimer les détours :
            l'ordre définitif est calculé par ShortestPathFinder.
        duree: durée de la tournée (s), temps sur place compris.
    """

    ordre: list[int] = field(default_factory=lambda: [0, 0])
    duree: float = 0.0


def _meilleure_insertion(
    ordre: list[int], p: int, l: int, D: list[list[float]]
) -> tuple[float, int, int]:
    """Où insérer l'enlèvement p et la livraison l pour le plus petit détour.

    Le trou i est l'espace entre ordre[i] et ordre[i + 1]. La livraison va
    dans le même trou que l'enlèvement ou dans un trou suivant, donc toujours
    après lui.

    Args:
        ordre: tournée provisoire (indices d'arrêts, de 0 à 0).
        p, l: indices d'arrêt de l'enlèvement et de la livraison à insérer.
        D: distances (m) entre arrêts, sans inf.

    Returns:
        (détour en m, trou de l'enlèvement, trou de la livraison)
    """
    meilleure = (math.inf, 0, 0)
    for i in range(len(ordre) - 1):
        a, b = ordre[i], ordre[i + 1]
        for j in range(i, len(ordre) - 1):
            if i == j:  # a -> p -> l -> b
                detour = D[a][p] + D[p][l] + D[l][b] - D[a][b]
            else:  # a -> p -> b ... c -> l -> d
                c, d = ordre[j], ordre[j + 1]
                detour = D[a][p] + D[p][b] - D[a][b]
                detour += D[c][l] + D[l][d] - D[c][d]
            if detour < meilleure[0]:
                meilleure = (detour, i, j)
    return meilleure


def _inserer(
    charge: Charge, k: int, finder: ShortestPathFinder, D: list[list[float]]
) -> None:
    """Ajoute la livraison finder.livraisons[k] au meilleur endroit de la
    tournée provisoire `charge`, en modifiant son ordre et sa durée.
    `D` : distances (m) entre arrêts. Ne renvoie rien."""
    # Indices d'arrêt de l'enlèvement et de la livraison k (voir finder.arrets).
    p, l = 2 * k + 1, 2 * k + 2
    detour, i, j = _meilleure_insertion(charge.ordre, p, l, D)
    # l avant p : insérer p d'abord décalerait le trou j.
    charge.ordre.insert(j + 1, l)
    charge.ordre.insert(i + 1, p)
    charge.duree += detour / VITESSE_LIVREUR
    charge.duree += finder._duree_service(p) + finder._duree_service(l)


def _duree_avec(
    charge: Charge, k: int, finder: ShortestPathFinder, D: list[list[float]]
) -> float:
    """Renvoie la durée (s) qu'aurait la tournée `charge` avec la livraison
    finder.livraisons[k] en plus (`D` : distances entre arrêts). Ne modifie
    pas charge : sert à comparer les coursiers."""
    p, l = 2 * k + 1, 2 * k + 2
    detour, _, _ = _meilleure_insertion(charge.ordre, p, l, D)
    temps_sur_place = finder._duree_service(p) + finder._duree_service(l)
    return charge.duree + detour / VITESSE_LIVREUR + temps_sur_place


def _trier_par_duree(
    numeros: list[int], finder: ShortestPathFinder, D: list[list[float]]
) -> list[int]:
    """Renvoie les `numeros` de livraisons (indices dans finder.livraisons)
    triés de la plus longue à la plus courte (durée d'une tournée qui ne
    ferait que cette livraison)."""

    def duree_seule(k: int) -> float:
        """Durée (s) d'une tournée qui ne ferait que la livraison k."""
        return _duree_avec(Charge(), k, finder, D)

    return sorted(numeros, key=duree_seule, reverse=True)


def _choisir_coursier(
    charges: dict[int, Charge], k: int, finder: ShortestPathFinder, D: list[list[float]]
) -> int:
    """Renvoie l'id du coursier qui aurait la tournée la moins longue avec la
    livraison finder.livraisons[k] en plus (le premier en cas d'égalité).
    `charges` : tournée provisoire de chaque coursier, par id."""
    durees = {}
    for id_coursier, charge in charges.items():
        durees[id_coursier] = _duree_avec(charge, k, finder, D)
    # Clé (id du coursier) dont la durée est la plus petite.
    return min(durees, key=durees.__getitem__)


def repartir(
    carte: RouteGraph, demande: DemandeLivraisons, coursiers: list[Coursier]
) -> dict[int, list[Livraison]]:
    """Répartit les livraisons sans coursier, en cherchant à ce que le dernier
    coursier rentre le plus tôt possible (heuristique, pas forcément optimal).

    De la plus longue à la plus courte, chaque livraison va au coursier qui
    aurait la tournée la moins longue avec elle. Les livraisons déjà assignées
    ne bougent pas, mais comptent dans la durée de leur coursier.

    Args:
        carte: le plan de la ville.
        demande: entrepôt, heure de départ et toutes les livraisons à faire.
        coursiers: coursiers disponibles, avec leurs livraisons déjà assignées.

    Returns:
        {id du coursier: livraisons à lui ajouter}. Les coursiers ne sont pas
        modifiés. Vide s'il n'y a aucun coursier.

    Raises:
        TourneeImpossible: un arrêt est inaccessible, ou ne permet pas de
            revenir à l'entrepôt.
    """
    if not coursiers:
        return {}

    # Un seul finder pour toutes les livraisons : son constructeur est coûteux.
    finder = ShortestPathFinder(carte, demande)
    D = finder._matrice_distances()
    if any(math.inf in ligne for ligne in D):
        raise TourneeImpossible(
            "Répartition impossible : certains arrêts sont inaccessibles "
            "depuis l'entrepôt (ou ne permettent pas d'y revenir)"
        )

    # id d'une livraison -> son numéro k dans finder.livraisons
    numeros = {livraison.id: k for k, livraison in enumerate(finder.livraisons)}

    charges: dict[int, Charge] = {}
    deja_assignees: set[int] = set()
    for coursier in coursiers:
        assert coursier.id is not None  # attribué par l'API (add-coursiers)
        ses_livraisons = [numeros[livraison.id] for livraison in coursier.livraisons]
        deja_assignees.update(ses_livraisons)

        charge = Charge()
        for k in _trier_par_duree(ses_livraisons, finder, D):
            _inserer(charge, k, finder, D)
        charges[coursier.id] = charge

    restantes = [k for k in numeros.values() if k not in deja_assignees]

    # Chaque livraison va au coursier qui finirait le plus tôt avec elle.
    ajouts: dict[int, list[Livraison]] = {id_coursier: [] for id_coursier in charges}
    for k in _trier_par_duree(restantes, finder, D):
        id_choisi = _choisir_coursier(charges, k, finder, D)
        _inserer(charges[id_choisi], k, finder, D)
        ajouts[id_choisi].append(finder.livraisons[k])
    return ajouts
