"""Point d'entrée de l'API vers le modèle : une carte, des coursiers et la
demande de livraisons chargée.

Chaque coursier a les livraisons qu'on lui assigne et sa propre tournée.
Les livraisons de la demande ne sont assignées à aucun coursier au
chargement : c'est l'API (route assignLivraisons) qui les répartit.
"""

from pathlib import Path

from AutoAssign.autoAssign import repartir
from coursier.coursier import Coursier
from erreurs import (
    AdressesInconnues,
    AucunCoursier,
    AucuneLivraisonAssignee,
    CoursierInconnu,
    LivraisonEnDouble,
    LivraisonsInconnues,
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
        """Planification vide (sans coursier ni demande) sur la `carte` donnée."""
        self.carte = carte
        self.coursiers: dict[int, Coursier] = {}
        self.demande: DemandeLivraisons | None = None

    def coursier(self, id: int) -> Coursier:
        """Renvoie le coursier d'id `id`.

        Raises:
            CoursierInconnu: aucun coursier avec cet id.
        """
        if id not in self.coursiers:
            raise CoursierInconnu(id)
        return self.coursiers[id]

    def supprimer_coursier(self, id: int) -> None:
        """Supprime le coursier d'id `id`. Ses livraisons restent dans la
        demande, sans coursier.

        Raises:
            CoursierInconnu: aucun coursier avec cet id.
        """
        self.coursier(id)  # lève CoursierInconnu si l'id n'existe pas
        del self.coursiers[id]

    def charger_demandes(self, fichier: str | Path) -> DemandeLivraisons:
        """Charge le fichier XML de demandes `fichier` et renvoie la demande.
        Les livraisons et la tournée de chaque coursier sont effacées, même si
        le fichier est refusé : elles portaient sur l'ancienne demande. Si le
        fichier est refusé, aucune demande ne reste chargée.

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

    def verifier_adresses(self, demande: DemandeLivraisons) -> None:
        """Vérifie que chaque adresse de `demande` existe sur la carte.

        Le parseur ne vérifie que le format du fichier. On contrôle ici que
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

    def supprimer_livraison(self, id: int) -> DemandeLivraisons:
        """Retire la livraison d'id `id` de la demande et des coursiers, et
        invalide les tournées qui en dépendent.

        Returns:
            La demande mise à jour.

        Raises:
            LivraisonsNonChargees: aucune demande chargée.
            LivraisonsInconnues: aucune livraison avec cet id.
        """
        if self.demande is None:
            raise LivraisonsNonChargees()

        if not any(l.id == id for l in self.demande.livraisons):
            raise LivraisonsInconnues([id])

        # Suppression dans la demande globale. [:] modifie la liste sur place
        # (DemandeLivraisons est frozen : on ne peut pas réassigner l'attribut).
        self.demande.livraisons[:] = [
            l for l in self.demande.livraisons if l.id != id
        ]

        # Suppression des assignations correspondantes.
        for coursier in self.coursiers.values():
            if any(l.id == id for l in coursier.livraisons):
                coursier.livraisons = [
                    l for l in coursier.livraisons if l.id != id
                ]
                coursier.tournee = None

        return self.demande

    def assigner_automatiquement(
        self, ids: list[int], assignees: dict[int, list[int]]
    ) -> None:
        """Assigne d'abord les livraisons données à la main (assignees : id de
        coursier -> ids de livraisons), puis répartit les autres livraisons de
        la demande entre les coursiers d'ids donnés, en cherchant à ce que le
        dernier rentre le plus tôt possible (voir AutoAssign.repartir).

        Les coursiers absents de assignees perdent leurs livraisons précédentes
        (le front est la source de vérité). Toute tournée d'un coursier dont
        les livraisons changent est remise à null, sans être recalculée.
        Si une erreur survient, rien n'est modifié.

        Raises:
            LivraisonsNonChargees: aucune demande chargée.
            AucunCoursier: aucun coursier choisi alors qu'il reste des livraisons
                libres à répartir.
            CoursierInconnu: un id de coursier n'existe pas.
            LivraisonsInconnues: un id de livraison n'existe pas dans la demande.
            LivraisonEnDouble: une livraison est donnée à plusieurs coursiers.
            TourneeImpossible: un arrêt à répartir est inaccessible.
        """
        if self.demande is None:
            raise LivraisonsNonChargees()
        choisis = [self.coursier(i) for i in dict.fromkeys(ids)]

        par_id = {l.id: l for l in self.demande.livraisons}
        # Parcourt les ids de livraisons de tous les coursiers de assignees.
        inconnues = [i for ids_l in assignees.values() for i in ids_l if i not in par_id]
        if inconnues:
            raise LivraisonsInconnues(inconnues)
        for id_coursier in assignees:
            self.coursier(id_coursier)  # CoursierInconnu si absent

        manuelles = [i for ids_l in assignees.values() for i in ids_l]
        # Ids présents plus d'une fois = donnés à plusieurs coursiers.
        doublons = sorted({i for i in manuelles if manuelles.count(i) > 1})
        if doublons:
            raise LivraisonEnDouble(doublons)

        # Calcul complet avant toute modification : en cas d'erreur, rien ne bouge.
        nouvelles = {
            id_c: [par_id[i] for i in assignees.get(id_c, [])]
            for id_c in self.coursiers
        }
        libres = self.livraisons_non_assignees(nouvelles)
        if libres:
            if not choisis:
                raise AucunCoursier()
            for id_c, ajouts in self._repartir_libres(libres, choisis, nouvelles).items():
                nouvelles[id_c] += ajouts

        for id_c, coursier in self.coursiers.items():
            coursier.remplacer_livraisons(nouvelles[id_c])

    def _repartir_libres(
        self,
        libres: list[Livraison],
        choisis: list[Coursier],
        prevues: dict[int, list[Livraison]],
    ) -> dict[int, list[Livraison]]:
        """Livraisons libres à ajouter à chaque coursier choisi, en tenant
        compte de celles déjà prévues pour lui (prevues : id de coursier ->
        livraisons). Ne modifie rien."""
        # Des copies, car les livraisons prévues ne sont pas encore celles des
        # vrais coursiers.
        copies = [Coursier(id=c.id, livraisons=prevues[c.id]) for c in choisis]
        # repartir distribue toute livraison qu'aucun coursier reçu n'a : on ne
        # lui donne donc pas celles des coursiers non choisis.
        livraisons = [l for copie in copies for l in copie.livraisons] + libres
        demande = DemandeLivraisons(
            self.demande.adresse_entrepot, self.demande.heure_depart, livraisons
        )
        return repartir(self.carte, demande, copies)

    def calculer_tournee(self, id: int) -> Tournee:
        """Calcule la tournée du coursier d'id `id` pour les livraisons qui lui
        sont assignées (la demande chargée donne l'entrepôt et l'heure de
        départ), la lui enregistre et la renvoie.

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

    def livraisons_non_assignees(
        self, par_coursier: dict[int, list[Livraison]] | None = None
    ) -> list[Livraison]:
        """Livraisons de la demande qu'aucun coursier n'a, dans l'ordre de
        la demande. Par défaut, on regarde les livraisons actuelles des
        coursiers ; par_coursier permet de regarder une répartition prévue.

        Raises:
            LivraisonsNonChargees: aucune demande chargée.
        """
        if self.demande is None:
            raise LivraisonsNonChargees()
        if par_coursier is None:
            # Une livraison ne connaît pas son coursier : on regarde donc les
            # listes de tous les coursiers.
            par_coursier = {i: c.livraisons for i, c in self.coursiers.items()}
        assignees = {l.id for livraisons in par_coursier.values() for l in livraisons}
        return [l for l in self.demande.livraisons if l.id not in assignees]

    def _points(self, livraisons: list[Livraison]) -> list[Passage]:
        """Renvoie un Passage pour l'enlèvement puis la livraison de chacune
        des `livraisons`, avec ses coordonnées (sans horaires)."""
        points = []
        for livraison in livraisons:
            for type, adresse in (
                (TypeArret.ENLEVEMENT, livraison.adresse_enlevement),
                (TypeArret.LIVRAISON, livraison.adresse_livraison),
            ):
                node = self.carte.nodes[adresse]
                points.append(Passage(adresse, node.latitude, node.longitude, type, livraison))
        return points
