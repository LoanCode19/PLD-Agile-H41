
import json
import os
import time

from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError


URL = os.getenv(
    "NOMINATIM_URL",
    "https://nominatim.openstreetmap.org/search"
)

_cache = {}
_lock = Lock()
_derniere_requete = 0.0


def geocode_address(adresse: str) -> tuple[float, float]:
    """Convertit une adresse textuelle en coordonnées GPS.

    Retourne un tuple (latitude, longitude).
    """
    global _derniere_requete

    adresse = adresse.strip()

    if not adresse:
        raise ValueError("L'adresse ne peut pas être vide.")

    with _lock:
        if adresse in _cache:
            return _cache[adresse]

        params = urlencode({
            "q": adresse,
            "format": "jsonv2",
            "limit": 1,
            "countrycodes": "fr"
        })

        requete = Request(
            f"{URL}?{params}",
            headers={
                "User-Agent": "PLD-Agile-H41-INSA-Lyon/1.0",
                "Accept": "application/json"
            }
        )

        # Respecter la limite d'une requête par seconde.
        attente = 1.0 - (time.monotonic() - _derniere_requete)

        if attente > 0:
            time.sleep(attente)

        try:
            with urlopen(requete, timeout=5) as reponse:
                resultats = json.load(reponse)

        except (URLError, TimeoutError, ValueError) as e:
            raise RuntimeError(
                "Impossible de contacter le service de géocodage."
            ) from e

        finally:
            _derniere_requete = time.monotonic()

        if not resultats:
            raise ValueError(f"Adresse introuvable : {adresse}")

        latitude = float(resultats[0]["lat"])
        longitude = float(resultats[0]["lon"])

        coordonnees = (latitude, longitude)
        _cache[adresse] = coordonnees

        return coordonnees
