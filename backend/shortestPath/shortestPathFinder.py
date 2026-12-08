import heapq
import math
import time

from erreurs import AdressesInconnues, TourneeImpossible
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
from routeGraph.routeGraph import Edge, RouteGraph
from tournee.tournee import Passage, Tournee, TypeArret

VITESSE_LIVREUR = 15 / 3.6  # 15 km/h, en m/s (pour les horaires)
HEURE_MAX_RETOUR = 13 * 3600  # 13h00, en secondes après minuit
DELAI_MAX_CALCUL = 10.0  # s accordées à Held-Karp avant de garder l'approximation
Etat = tuple[int, int]  # (masque des arrêts visités, dernier arrêt)


class CalculTropLong(Exception):
    """Held-Karp n'a pas fini avant l'échéance (interne au module)."""


class ShortestPathFinder:
    """Calcule la tournée d'un coursier : plus courts chemins entre ses arrêts
    (Dijkstra), puis ordre de passage (Held-Karp, ou plus proche voisin si
    c'est trop long)."""

    def __init__(
        self,
        graph: RouteGraph,
        demande: DemandeLivraisons,
        livraisons: list[Livraison] | None = None,
    ):
        """Prépare le calcul : liste les arrêts et lance un Dijkstra depuis
        chacun (c'est la partie coûteuse).

        Args:
            graph: la carte.
            demande: donne l'entrepôt et l'heure de départ.
            livraisons: les livraisons à faire (celles d'un coursier) ;
                si None, toutes celles de la demande.

        Raises:
            AdressesInconnues: un arrêt n'existe pas sur la carte.
        """
        self.graph = graph
        self.demande_livraisons = demande
        self.livraisons: list[Livraison] = list(
            demande.livraisons if livraisons is None else livraisons
        )
        self.adresse_entrepot: int = demande.adresse_entrepot
        #   0      entrepôt
        #   2i + 1 enlèvement de la livraison i
        #   2i + 2 livraison de la livraison i
        self.arrets: list[int] = [self.adresse_entrepot]
        for livraison in self.livraisons:
            self.arrets.append(livraison.adresse_enlevement)
            self.arrets.append(livraison.adresse_livraison)

        inconnues = [a for a in self.arrets if a not in graph]
        if inconnues:
            # Déjà vérifié au chargement (Planification.charger_demandes) ;
            # gardé comme filet de sécurité quand la classe est utilisée seule.
            raise AdressesInconnues(inconnues)

        adresses = set(self.arrets)

        # distances[a][b] = plus courte distance (m) de l'adresse a à
        # l'adresse b.
        self.distances: dict[int, dict[int, float]] = {
            adresse: {} for adresse in adresses
        }

        # predecesseurs[source][noeud] = tronçon qui mène à noeud sur le plus
        # court chemin depuis source (pour reconstruire les trajets).
        self.predecesseurs: dict[int, dict[int, Edge]] = {
            adresse: {} for adresse in adresses
        }

        for adresse in adresses:
            self._dijkstra(adresse, adresses)

    def calculer_tournee(self, delai: float = DELAI_MAX_CALCUL) -> Tournee:
        """Renvoie la Tournee : nœuds du graphe à parcourir, de l'entrepôt à
        l'entrepôt.

        Chaque nœud est un Passage : les arrêts (entrepôt, enlèvement,
        livraison) portent leurs horaires et leur livraison, les simples
        passages non. Une tournée qui rentre après HEURE_MAX_RETOUR est quand
        même renvoyée, avec depasse_heure_max = True.

        L'ordre des arrêts est optimal si Held-Karp finit en moins de delai
        secondes, sinon c'est celui du plus proche voisin.

        Raises:
            TourneeImpossible: un arrêt est inaccessible.
        """
        echeance = time.monotonic() + delai
        # L'approximation ne prend que quelques ms : on la calcule d'abord,
        # comme solution de secours. Pas de thread : en Python on ne peut pas
        # tuer un thread, et le GIL l'empêcherait de tourner vraiment en
        # parallèle ; Held-Karp regarde donc lui-même le chronomètre.
        ordre, horaires = self.plus_proche_voisin()
        try:
            ordre, horaires = self.held_karp(echeance)
        except CalculTropLong:
            pass  # trop long : on garde l'approximation
        chemin = [self._passage_arret(ordre[0], horaires[0])]
        depasse_heure_max = horaires[-1][0] > HEURE_MAX_RETOUR
        for k in range(1, len(ordre)):
            depart = self.arrets[ordre[k - 1]]
            arrivee = self.arrets[ordre[k]]
            for noeud in self._noeuds_entre(depart, arrivee):
                chemin.append(self._passage(noeud, TypeArret.PASSAGE))  # simple passage
            chemin.append(self._passage_arret(ordre[k], horaires[k]))
        return Tournee(chemin, depasse_heure_max)

    def _dijkstra(self, source: int, cibles: set[int]) -> None:
        """Remplit distances[source] et predecesseurs[source] par un Dijkstra
        depuis l'adresse `source`. S'arrête dès que toutes les adresses
        `cibles` sont atteintes. Poids d'un tronçon = sa longueur (m).
        """

        def relacher(troncon: Edge, distance_origine: float) -> None:
            """Si passer par ce tronçon raccourcit le trajet jusqu'à sa
            destination, on retient la nouvelle distance et ce tronçon."""
            nouvelle = distance_origine + troncon.length
            if nouvelle < distance.get(troncon.destination, math.inf):
                distance[troncon.destination] = nouvelle
                predecesseurs[troncon.destination] = troncon
                heapq.heappush(tas, (nouvelle, troncon.destination))

        distance = {source: 0.0}
        predecesseurs = self.predecesseurs[source]
        restantes = set(cibles)
        visited = set()
        tas = [(0.0, source)]

        while tas and restantes:
            d, noeud = heapq.heappop(tas)
            if noeud in visited:
                continue  # entrée périmée : déjà atteint par un chemin plus court
            visited.add(noeud)
            restantes.discard(noeud)
            for troncon in self.graph.get_connections(noeud):
                relacher(troncon, d)
        self.distances[source] = {c: distance[c] for c in cibles if c in visited}

    def _noeuds_entre(self, depart: int, arrivee: int) -> list[int]:
        """Renvoie les nœuds traversés entre les adresses depart et arrivee
        (tous deux exclus), dans l'ordre du trajet."""
        noeuds = []
        if depart == arrivee:
            return noeuds
        # On remonte les prédécesseurs depuis l'arrivée, puis on inverse.
        predecesseurs = self.predecesseurs[depart]
        noeud = predecesseurs[arrivee].origin
        while noeud != depart:
            noeuds.append(noeud)
            noeud = predecesseurs[noeud].origin
        noeuds.reverse()
        return noeuds

    def held_karp(
        self, echeance: float | None = None
    ) -> tuple[list[int], list[tuple[float, float]]]:
        """Renvoie l'ordre de passage optimal (indices d'arrêts, de 0 à 0) et
        les horaires (arrivée, départ) de chaque arrêt de l'ordre, en secondes
        après minuit.

        Programmation dynamique : couche[état] = plus courte distance depuis
        l'entrepôt pour atteindre cet état ; parent[état] = état d'avant.

        Args:
            echeance: heure limite (de time.monotonic()) ; None = pas de limite.

        Raises:
            CalculTropLong: echeance dépassée.
            TourneeImpossible: un arrêt est inaccessible.
        """
        n = len(self.arrets)
        D = self._matrice_distances()
        if n == 1:
            return [0, 0], self._horaires([0, 0], D)

        couche, parent = self._etats_de_depart(D)
        # n - 1 arrêts hors entrepôt ; la 1re couche en visite déjà un.
        for _ in range(n - 2):
            couche = self._couche_suivante(couche, parent, D, echeance)

        etat_final = self._meilleur_retour(couche, D)
        ordre = self._reconstruire_ordre(etat_final, parent)
        horaires = self._horaires(ordre, D)  # horaires[-1][0] = heure de retour
        return ordre, horaires

    def _matrice_distances(self) -> list[list[float]]:
        """Renvoie la matrice D des distances entre arrêts : D[i][j] =
        distance (m) de l'arrêt i à l'arrêt j, inf si inaccessible."""
        return [
            [self.distances[a].get(b, math.inf) for b in self.arrets]
            for a in self.arrets
        ]

    @staticmethod
    def _bit(arret: int) -> int:
        """Renvoie le bit de l'arrêt d'indice `arret` dans le masque des
        arrêts visités (l'entrepôt n'en a pas : l'arrêt 1 a le bit 0)."""
        return 1 << (arret - 1)

    def _peut_visiter(self, masque: int, arret: int) -> bool:
        """True si l'arrêt `arret` peut être le prochain, sachant les arrêts
        déjà visités (`masque`) : pas encore visité et, si c'est une
        livraison, colis déjà enlevé."""
        if masque & self._bit(arret):
            return False  # déjà visité
        est_livraison = arret % 2 == 0
        if est_livraison:
            enlevement = arret - 1
            # On ne peut livrer que si le colis a déjà été enlevé.
            return bool(masque & self._bit(enlevement))
        return True  # un enlèvement est toujours possible

    def _etats_de_depart(
        self, D: list[list[float]]
    ) -> tuple[dict[Etat, float], dict[Etat, Etat | None]]:
        """Renvoie la première couche de Held-Karp (états avec un seul arrêt
        visité : forcément un enlèvement, d'indice impair) avec la distance
        depuis l'entrepôt, et le dict parent initial (None pour ces états)."""
        couche: dict[Etat, float] = {}
        parent: dict[Etat, Etat | None] = {}
        # Indices impairs = enlèvements (voir self.arrets).
        for enlevement in range(1, len(self.arrets), 2):
            etat = (self._bit(enlevement), enlevement)
            couche[etat] = D[0][enlevement]  # entrepôt -> cet enlèvement
            parent[etat] = None
        return couche, parent

    def _couche_suivante(
        self,
        couche: dict[Etat, float],
        parent: dict[Etat, Etat | None],
        D: list[list[float]],
        echeance: float | None = None,
    ) -> dict[Etat, float]:
        """Renvoie la couche suivante de Held-Karp : les états avec un arrêt
        visité de plus que ceux de `couche`, et leur plus courte distance.
        Complète `parent` au passage.

        Raises:
            CalculTropLong: `echeance` dépassée.
        """
        suivante: dict[Etat, float] = {}
        for (masque, dernier), distance in couche.items():
            # Vérifié à chaque état : une couche seule peut durer des secondes.
            if echeance is not None and time.monotonic() >= echeance:
                raise CalculTropLong()
            for arret in range(1, len(self.arrets)):
                if not self._peut_visiter(masque, arret):
                    continue
                etat = (masque | self._bit(arret), arret)  # arret ajouté au masque
                nouvelle = distance + D[dernier][arret]
                if nouvelle < suivante.get(etat, math.inf):
                    suivante[etat] = nouvelle
                    parent[etat] = (masque, dernier)
        return suivante

    def _meilleur_retour(self, couche: dict[Etat, float], D: list[list[float]]) -> Etat:
        """Renvoie l'état de la dernière `couche` qui minimise la distance,
        retour à l'entrepôt compris.

        Raises:
            TourneeImpossible: aucun état ne permet de revenir à l'entrepôt.
        """
        meilleur_etat = None
        meilleure_distance = math.inf
        for etat, distance in couche.items():
            _, dernier = etat
            totale = distance + D[dernier][0]
            if totale < meilleure_distance:
                meilleur_etat = etat
                meilleure_distance = totale
        if meilleur_etat is None:
            raise TourneeImpossible(
                "Aucune tournée possible : certains arrêts sont inaccessibles "
                "depuis l'entrepôt (ou ne permettent pas d'y revenir)"
            )
        return meilleur_etat

    def _reconstruire_ordre(
        self, etat_final: Etat, parent: dict[Etat, Etat | None]
    ) -> list[int]:
        """Renvoie l'ordre des arrêts (indices, de 0 à 0) qui mène à
        `etat_final`, en remontant le dict `parent`."""
        ordre = []
        etat = etat_final
        while etat is not None:
            _, dernier = etat
            ordre.append(dernier)
            etat = parent[etat]
        ordre.append(0)  # départ de l'entrepôt
        ordre.reverse()
        ordre.append(0)  # retour à l'entrepôt
        return ordre

    def _horaires(
        self, ordre: list[int], D: list[list[float]]
    ) -> list[tuple[float, float]]:
        """Renvoie (heure d'arrivée, heure de départ) de chaque arrêt de
        `ordre`, en secondes après minuit (`D` : distances entre arrêts)."""
        heure = float(self.demande_livraisons.heure_depart)
        horaires = [(heure, heure)]  # départ de l'entrepôt
        for k in range(1, len(ordre)):
            precedent = ordre[k - 1]
            arret = ordre[k]
            arrivee = heure + D[precedent][arret] / VITESSE_LIVREUR
            heure = arrivee + self._duree_service(arret)
            horaires.append((arrivee, heure))
        return horaires

    def _duree_service(self, arret: int) -> int:
        """Renvoie la durée (s) passée sur place à l'arrêt d'indice `arret`."""
        if arret == 0:
            return 0  # entrepôt
        # Arrêts 2k+1 et 2k+2 -> livraison k.
        livraison = self.livraisons[(arret - 1) // 2]
        est_enlevement = arret % 2 == 1
        if est_enlevement:
            return livraison.duree_enlevement
        return livraison.duree_livraison

    def _passage_arret(self, arret: int, horaire: tuple[float, float]) -> Passage:
        """Renvoie le Passage à l'arrêt d'indice arret, avec ses horaires
        `horaire` = (arrivée, départ)."""
        if arret == 0:
            return self._passage(
                self.adresse_entrepot, TypeArret.ENTREPOT, None, horaire
            )
        livraison = self.livraisons[(arret - 1) // 2]
        est_enlevement = arret % 2 == 1
        type = TypeArret.ENLEVEMENT if est_enlevement else TypeArret.LIVRAISON
        return self._passage(self.arrets[arret], type, livraison, horaire)

    def _passage(
        self,
        adresse: int,
        type: TypeArret,
        livraison: Livraison | None = None,
        horaire: tuple[float, float] | tuple[None, None] = (None, None),
    ) -> Passage:
        """Renvoie le Passage par le nœud `adresse` (coordonnées lues dans le
        graphe), de type `type`, avec sa livraison et ses horaires s'il y en a."""
        noeud = self.graph.nodes[adresse]
        heure_arrivee, heure_depart = horaire
        return Passage(
            adresse=adresse,
            latitude=noeud.latitude,
            longitude=noeud.longitude,
            type=type,
            livraison=livraison,
            heure_arrivee=heure_arrivee,
            heure_depart=heure_depart,
        )

    def plus_proche_voisin(self) -> tuple[list[int], list[tuple[float, float]]]:
        """Renvoie un ordre de passage approché (plus rapide que Held-Karp) et
        ses horaires, au même format que held_karp().

        Algorithme du plus proche voisin : on part de l'entrepôt, on va à
        l'arrêt le plus proche non visité, et on répète jusqu'à ce que tous
        les arrêts soient visités, puis on revient à l'entrepôt.

        Raises:
            TourneeImpossible: un arrêt est inaccessible, ou ne permet pas de
                revenir à l'entrepôt.
        """
        D = self._matrice_distances()
        ordre = [0]  # départ de l'entrepôt
        masque = 0  # aucun arrêt visité
        while len(ordre) < len(self.arrets):
            dernier = ordre[-1]
            # Arrêt autorisé le plus proche du dernier arrêt visité.
            prochain = min(
                (
                    a
                    for a in range(1, len(self.arrets))
                    if self._peut_visiter(masque, a)
                ),
                key=lambda a: D[dernier][a],
            )
            ordre.append(prochain)
            masque |= self._bit(prochain)
        ordre.append(0)  # retour à l'entrepôt
        horaires = self._horaires(ordre, D)
        if horaires[-1][0] == math.inf:  # un des trajets est impossible
            raise TourneeImpossible(
                "Aucune tournée possible : certains arrêts sont inaccessibles "
                "depuis l'entrepôt (ou ne permettent pas d'y revenir)"
            )
        return ordre, horaires
