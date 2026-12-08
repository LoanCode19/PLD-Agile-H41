"""Géolocalisation : d'une adresse texte (via Nominatim, le géocodage
d'OpenStreetMap) à des coordonnées, puis à l'intersection la plus proche
sur la carte."""

import logging
import math
from dataclasses import dataclass

import requests
from erreurs import AdresseHorsCarte, AdresseNonTrouvee, ServiceGeocodeIndisponible
from routeGraph.routeGraph import Node

logger = logging.getLogger(__name__)

_RAYON_TERRE_M = 6_371_000.0
# Au-delà, l'adresse est considérée comme hors de la carte.
DISTANCE_MAX_INTERSECTION_M = 200.0
_URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Nominatim refuse les requêtes sans User-Agent.
_ENTETES_NOMINATIM = {"User-Agent": "PLD-Agile-H41/1.0 (application de livraison)"}


@dataclass(frozen=True)
class PointGeocode:
    """Point géographique renvoyé par le géocodage d'une adresse."""

    latitude: float
    longitude: float
    nom_complet: str
    type: str
    importance: float


def geocoder(adresse: str) -> PointGeocode:
    """Géocode une adresse avec Nominatim (premier résultat seulement).

    Args:
        adresse: adresse en texte libre (ex : "Gare Part-Dieu, Lyon").

    Returns:
        Le point trouvé (coordonnées, nom complet, type, importance).

    Raises:
        AdresseNonTrouvee: Nominatim ne trouve pas l'adresse.
        ServiceGeocodeIndisponible: Nominatim injoignable ou réponse invalide.
    """
    try:
        response = requests.get(
            _URL_NOMINATIM,
            params={"q": adresse, "format": "json", "limit": 1},
            headers=_ENTETES_NOMINATIM,
            timeout=10,
        )
        response.raise_for_status()
        resultats = response.json()
    except (requests.exceptions.RequestException, ValueError) as e:
        logger.warning("Erreur lors de l'appel à Nominatim: %s", e)
        raise ServiceGeocodeIndisponible() from e

    if not isinstance(resultats, list):
        logger.warning("Réponse Nominatim inattendue: %r", resultats)
        raise ServiceGeocodeIndisponible()

    if not resultats:
        raise AdresseNonTrouvee(adresse)

    resultat = resultats[0]
    try:
        latitude = float(resultat["lat"])
        longitude = float(resultat["lon"])
        importance = float(resultat.get("importance") or 0)
    except (KeyError, TypeError, ValueError) as e:
        logger.warning("Résultat Nominatim invalide %r: %s", resultat, e)
        raise ServiceGeocodeIndisponible() from e

    return PointGeocode(
        latitude=latitude,
        longitude=longitude,
        nom_complet=str(resultat.get("display_name") or adresse),
        type=str(resultat.get("type") or "unknown"),
        importance=importance,
    )


def _distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Renvoie la distance en mètres entre les points (lat1, lon1) et
    (lat2, lon2), en degrés.

    Formule de haversine : distance « à vol d'oiseau » sur la sphère
    terrestre, précise à quelques mètres près à l'échelle d'une ville.
    """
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


def node_de_adresse(adresse: str, nodes: dict[int, Node]) -> Node:
    """Renvoie l'intersection de la carte la plus proche d'une adresse texte
    (géocodée avec Nominatim).

    Args:
        adresse: adresse en texte libre.
        nodes: intersections de la carte (``carte.nodes``).

    Raises:
        AdresseNonTrouvee, ServiceGeocodeIndisponible: voir ``geocoder``.
        AdresseHorsCarte: l'intersection la plus proche est à plus de
            ``DISTANCE_MAX_INTERSECTION_M`` mètres.
    """
    point = geocoder(adresse)
    node = nodes[findClosestCorner((point.latitude, point.longitude), nodes)]
    distance = _distance(point.latitude, point.longitude, node.latitude, node.longitude)
    if distance > DISTANCE_MAX_INTERSECTION_M:
        raise AdresseHorsCarte(adresse, distance, DISTANCE_MAX_INTERSECTION_M)
    return node
