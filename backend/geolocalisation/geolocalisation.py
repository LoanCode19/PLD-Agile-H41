"""Recherche du nœud (intersection) le plus proche d'un point géographique."""

import math

from routeGraph.routeGraph import Node

_RAYON_TERRE_M = 6_371_000.0


def _distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance en mètres entre deux points (latitude, longitude)."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * _RAYON_TERRE_M * math.asin(math.sqrt(a))


def findClosestCorner(
    point: tuple[float, float],
    nodes: dict[int, Node] | list[Node],
) -> int:
    """Renvoie l'id du nœud le plus proche du point ``(latitude, longitude)``.

    Args:
        point: coordonnées ``(latitude, longitude)``.
        nodes: ``carte.nodes`` (``dict[int, Node]``) ou une ``list[Node]``.

    Raises:
        ValueError: si ``nodes`` est vide.
    """
    if not nodes:
        raise ValueError("Aucun nœud fourni")

    lat, lon = point
    liste_nodes = nodes.values() if isinstance(nodes, dict) else nodes
    plus_proche = min(
        liste_nodes,
        key=lambda node: _distance(lat, lon, node.latitude, node.longitude),
    )
    return plus_proche.id
