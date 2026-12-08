"""Point d'entrée de l'API vers le modèle : une carte, des coursiers et la
demande de livraisons chargée.

Chaque coursier a les livraisons qu'on lui assigne et sa propre tournée.
Les livraisons de la demande ne sont assignées à aucun coursier au
chargement : c'est l'API (route assignLivraisons) qui les répartit.
"""

import random
from pathlib import Path

from coursier.coursier import Coursier
from erreurs import (
    AdressesInconnues,
    AucunCoursier,
    AucuneLivraisonAssignee,
    CoursierInconnu,
    LivraisonsNonChargees,
)
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison, charger_livraisons
from routeGraph.routeGraph import RouteGraph
from shortestPath.shortestPathFinder import ShortestPathFinder
from tournee.tournee import Passage, Tournee, TypeArret


class Planification:
    """La carte, les coursiers et la demande de livraisons chargée.

    Attributes:
        carte: le plan de la ville.
        coursiers: les coursiers par id ; vide tant qu'on n'en a pas créé
            (sans coursier, aucune tournée ne peut être calculée).
        demande: la demande chargée ; None tant qu'aucun fichier ne l'a été.
    """

    def __init__(self, carte: RouteGraph):
        self.carte = carte
        self.coursiers: dict[int, Coursier] = {}
        self.demande: DemandeLivraisons | None = None

    def coursier(self, id: int) -> Coursier:
        """Le coursier d'id donné.

        Raises:
            CoursierInconnu: aucun coursier avec cet id.
        """
        if id not in self.coursiers:
            raise CoursierInconnu(id)
        return self.coursiers[id]

    def charger_demandes(self, fichier: str | Path) -> DemandeLivraisons:
        """Charge un fichier XML de demandes. Les livraisons et la tournée de
        chaque coursier sont effacées, même si le fichier est refusé : elles
        portaient sur l'ancienne demande. Si le fichier est refusé, aucune
        demande ne reste chargée.

        Raises:
            FichierLivraisonsInvalide: fichier illisible ou mal formé.
            AdressesInconnues: une adresse n'existe pas sur la carte.
        """
        # On oublie d'abord l'ancienne demande et ce qui en dépendait : si le
        # nouveau fichier est refusé (exception plus bas), il ne reste rien.
        self.demande = None
        for coursier in self.coursiers.values():
            coursier.livraisons = []
            coursier.tournee = None

        demande = charger_livraisons(fichier)
        self.verifier_adresses(demande)
        self.demande = demande
        return demande

    def verifier_adresses(self, demande: DemandeLivraisons):
        """Le parseur ne vérifie que le format du fichier. On contrôle ici que
        chaque adresse (entrepôt, enlèvements, livraisons) existe sur la
        carte avant d'accepter la demande : un fichier prévu pour une autre
        carte est ainsi refusé dès le chargement.

        Raises:
            AdressesInconnues: une adresse n'existe pas sur la carte.
        """
        adresses = [demande.adresse_entrepot]
        for livraison in demande.livraisons:
            adresses += [livraison.adresse_enlevement, livraison.adresse_livraison]
        inconnues = [a for a in adresses if a not in self.carte]
        if inconnues:
            raise AdressesInconnues(inconnues)

    def assigner_aleatoirement(self, ids: list[int]) -> None:
        """Répartit au hasard toutes les livraisons de la demande entre les
        coursiers d'ids donnés, à peu près équitablement (écart d'au plus une
        livraison). Les assignations et tournées précédentes sont remplacées
        pour tous les coursiers ; les tournées ne sont pas recalculées.

        Raises:
            AucunCoursier: aucun id donné.
            CoursierInconnu: un id ne correspond à aucun coursier.
            LivraisonsNonChargees: aucune demande chargée.
        """
        if self.demande is None:
            raise LivraisonsNonChargees()
        if not ids:
            raise AucunCoursier()
        choisis = [self.coursier(i) for i in dict.fromkeys(ids)]

        livraisons = list(self.demande.livraisons)
        random.shuffle(livraisons)
        for coursier in self.coursiers.values():
            coursier.livraisons = []
            coursier.tournee = None
        # Distribution à tour de rôle après mélange : répartition aléatoire et équilibrée.
        for index, livraison in enumerate(livraisons):
            choisis[index % len(choisis)].livraisons.append(livraison)

    def calculer_tournee(self, id: int) -> Tournee:
        """Calcule la tournée du coursier pour les livraisons qui lui sont
        assignées (la demande chargée donne l'entrepôt et l'heure de départ).

        Raises:
            CoursierInconnu: aucun coursier avec cet id.
            LivraisonsNonChargees: aucune demande chargée.
            AucuneLivraisonAssignee: le coursier n'a aucune livraison.
            TourneeImpossible: un arrêt est inaccessible.
        """
        coursier = self.coursier(id)
        if self.demande is None:
            raise LivraisonsNonChargees()
        if not coursier.livraisons:
            raise AucuneLivraisonAssignee(id)
        coursier.tournee = ShortestPathFinder(
            self.carte, self.demande, coursier.livraisons
        ).calculer_tournee()
        return coursier.tournee

    def points_livraisons(self) -> list[Passage]:
        """Enlèvements et livraisons de toute la demande, assignés ou non,
        avec leurs coordonnées pour les afficher sur la carte (sans horaires :
        ils ne font partie d'aucune tournée).

        Raises:
            LivraisonsNonChargees: aucune demande chargée.
        """
        if self.demande is None:
            raise LivraisonsNonChargees()
        return self._points(self.demande.livraisons)

    def points_non_assignes(self) -> list[Passage]:
        """Comme points_livraisons, mais seulement pour les livraisons
        qu'aucun coursier n'a.

        Raises:
            LivraisonsNonChargees: aucune demande chargée.
        """
        return self._points(self.livraisons_non_assignees())

    def livraisons_non_assignees(self) -> list[Livraison]:
        """Livraisons de la demande qu'aucun coursier n'a, dans l'ordre de
        la demande.

        Raises:
            LivraisonsNonChargees: aucune demande chargée.
        """
        if self.demande is None:
            raise LivraisonsNonChargees()
        # Une livraison ne connaît pas son coursier : on regarde donc les
        # listes de tous les coursiers.
        assignees = {l.id for c in self.coursiers.values() for l in c.livraisons}
        return [l for l in self.demande.livraisons if l.id not in assignees]

    def _points(self, livraisons: list[Livraison]) -> list[Passage]:
        """Enlèvement puis livraison de chaque livraison, avec coordonnées."""
        points = []
        for livraison in livraisons:
            for type, adresse in (
                (TypeArret.ENLEVEMENT, livraison.adresse_enlevement),
                (TypeArret.LIVRAISON, livraison.adresse_livraison),
            ):
                node = self.carte.nodes[adresse]
                points.append(Passage(adresse, node.latitude, node.longitude, type, livraison))
        return points
