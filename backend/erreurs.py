"""Erreurs metier du backend.

Une ``ErreurMetier`` est une erreur *prevue* : elle vient de l'utilisateur
(fichier invalide, actions dans le mauvais ordre...) et son message peut
etre affiche tel quel dans l'interface.

Le code metier leve ces erreurs sans rien savoir de HTTP. C'est ``api.py``
qui les transforme en reponse JSON, au format :

    {"erreur": {"code": "FICHIER_INVALIDE", "message": "...", "details": {...}}}

- ``code`` : identifiant stable, que le frontend peut tester ;
- ``message`` : texte lisible, destine a l'utilisateur ;
- ``details`` : donnees complementaires (ex : adresses inconnues).

Une erreur qui n'est PAS une ``ErreurMetier`` (TypeError, KeyError...) est
un bug : elle donne une erreur 500, sans etre deguisee en "fichier invalide".

Regle pour ajouter une classe : une classe par *reaction differente*
attendue cote frontend, pas une classe par message.
"""


class ErreurMetier(Exception):
    """Classe de base des erreurs prevues, affichables a l'utilisateur."""

    code = "ERREUR_METIER"
    status = 400  # code HTTP renvoye par l'API

    def __init__(self, message: str, details: dict | None = None):
        """`message` : texte affichable ; `details` : données
        complémentaires renvoyées au frontend (dict vide si None)."""
        super().__init__(message)
        self.message = message
        self.details = details or {}


# --- Fichiers uploades -------------------------------------------------------

class FichierInvalide(ErreurMetier):
    """Un fichier uploade est illisible ou ne respecte pas le format."""

    code = "FICHIER_INVALIDE"


class FichierCarteInvalide(FichierInvalide):
    """Le fichier de carte (plan) est invalide."""

    code = "CARTE_INVALIDE"


class FichierLivraisonsInvalide(FichierInvalide):
    """Le fichier de demandes de livraisons est invalide."""

    code = "LIVRAISONS_INVALIDES"


class FichierSauvegardeInvalide(FichierInvalide):
    """Le fichier de sauvegarde d'une planification est invalide."""

    code = "SAUVEGARDE_INVALIDE"


class AdressesInconnues(ErreurMetier):
    """Des adresses de la demande n'existent pas sur la carte chargee."""

    code = "ADRESSES_INCONNUES"

    def __init__(self, adresses: list[int]):
        """`adresses` : ids des intersections absentes de la carte."""
        super().__init__(
            f"Adresses absentes de la carte : {adresses[:5]}"
            f"{' ...' if len(adresses) > 5 else ''} (mauvaise carte ?)",
            details={"adresses": adresses},
        )


class LivraisonIncoherente(ErreurMetier):
    """Une livraison ajoutee a la main n'a pas de sens (ex : enlevement et
    livraison a la meme adresse, ou a l'entrepot)."""

    code = "LIVRAISON_INCOHERENTE"


# --- Etat de l'application ---------------------------------------------------

class DonneesManquantes(ErreurMetier):
    """Une action demande des donnees qui n'ont pas encore ete chargees."""

    code = "DONNEES_MANQUANTES"
    status = 409  # Conflict : la requete est valide, mais pas dans cet etat


class CarteNonChargee(DonneesManquantes):
    """Aucune carte n'a encore été uploadée."""

    code = "CARTE_NON_CHARGEE"

    def __init__(self):
        """Message fixe, sans paramètre."""
        super().__init__("Aucune carte chargée : uploadez d'abord une carte")


class LivraisonsNonChargees(DonneesManquantes):
    """Aucune demande de livraisons n'a encore été uploadée."""

    code = "LIVRAISONS_NON_CHARGEES"

    def __init__(self):
        """Message fixe, sans paramètre."""
        super().__init__(
            "Aucune livraison chargée : uploadez d'abord les livraisons"
        )


class AucuneLivraisonAssignee(DonneesManquantes):
    """On demande la tournee d'un coursier a qui rien n'a ete assigne."""

    code = "AUCUNE_LIVRAISON_ASSIGNEE"

    def __init__(self, id_coursier: int):
        """`id_coursier` : id du coursier concerné."""
        super().__init__(
            f"Aucune livraison assignée au coursier {id_coursier}",
            details={"coursier": id_coursier},
        )


# --- Ressources introuvables -------------------------------------------------

class CoursierInconnu(ErreurMetier):
    """Aucun coursier n'a l'id demandé."""

    code = "COURSIER_INCONNU"
    status = 404

    def __init__(self, id_coursier: int):
        """`id_coursier` : id du coursier concerné."""
        super().__init__(
            f"Aucun coursier avec l'id {id_coursier}",
            details={"coursier": id_coursier},
        )


class AucunCoursier(ErreurMetier):
    """Une assignation automatique demande au moins un coursier."""

    code = "AUCUN_COURSIER"
    status = 400

    def __init__(self):
        """Message fixe, sans paramètre."""
        super().__init__("Aucun coursier à qui assigner les livraisons")


class LivraisonsInconnues(ErreurMetier):
    """Des ids de livraisons n'existent pas dans la demande."""

    code = "LIVRAISONS_INCONNUES"
    status = 404

    def __init__(self, ids: list[int]):
        """`ids` : ids de livraisons introuvables."""
        super().__init__(
            f"Aucune livraison avec l'id {ids}", details={"livraisons": ids}
        )


class LivraisonEnDouble(ErreurMetier):
    """Une même livraison est assignée à plusieurs coursiers."""

    code = "LIVRAISON_EN_DOUBLE"
    status = 400

    def __init__(self, ids: list[int]):
        """`ids` : ids des livraisons données à plusieurs coursiers."""
        super().__init__(
            f"Livraisons assignées à plusieurs coursiers : {ids}",
            details={"livraisons": ids},
        )


# --- Calcul ------------------------------------------------------------------

class TourneeImpossible(ErreurMetier):
    """Les donnees sont valides mais aucune tournee ne peut etre calculee."""

    code = "TOURNEE_IMPOSSIBLE"
    status = 422  # Unprocessable : donnees comprises mais non traitables


# --- Géocodage ---------------------------------------------------------------

class AdresseNonTrouvee(ErreurMetier):
    """L'adresse demandée ne peut pas être trouvée via OpenStreetMap."""

    code = "ADRESSE_NON_TROUVEE"
    status = 400

    def __init__(self, adresse: str):
        """`adresse` : le texte saisi par l'utilisateur."""
        super().__init__(
            f"L'adresse '{adresse}' n'a pas pu être trouvée sur OpenStreetMap",
            details={"adresse": adresse},
        )


class AdresseHorsCarte(ErreurMetier):
    """L'adresse existe mais aucune intersection de la carte n'est assez
    proche (l'adresse est probablement en dehors de la carte chargée)."""

    code = "ADRESSE_HORS_CARTE"
    status = 400

    def __init__(self, adresse: str, distance_m: float, distance_max_m: float):
        """`adresse` : le texte saisi ; `distance_m` : distance (m) à
        l'intersection la plus proche ; `distance_max_m` : distance tolérée."""
        super().__init__(
            f"L'adresse '{adresse}' est à {distance_m:.0f} m de l'intersection "
            f"la plus proche (maximum {distance_max_m:.0f} m) : "
            "elle est probablement hors de la carte",
            details={
                "adresse": adresse,
                "distance": round(distance_m),
                "distanceMax": distance_max_m,
            },
        )


class ServiceGeocodeIndisponible(ErreurMetier):
    """Le service de géocodage (OpenStreetMap) est indisponible."""

    code = "SERVICE_GEOCODE_INDISPONIBLE"
    status = 503

    def __init__(self):
        """Message fixe, sans paramètre."""
        super().__init__(
            "Le service de géocodage est temporairement indisponible"
        )
