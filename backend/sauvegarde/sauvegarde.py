"""Sauvegarde d'une planification complète dans un fichier XML, et import.

Le fichier reprend tels quels les formats des fichiers d'entrée (plan et
demande de livraisons) : l'import réutilise donc leurs parseurs, et toutes
leurs vérifications. On y ajoute les coursiers et leurs livraisons :

    <?xml version='1.0' encoding='utf-8'?>
    <planification>
      <reseau>
        <noeud id="25175791" latitude="45.75406" longitude="4.857418"/>
        <troncon origine="25175791" destination="..." longueur="69.9" nomRue="..."/>
      </reseau>
      <demandeDeLivraisons>
        <entrepot adresse="342873658" heureDepart="8:0:0"/>
        <livraison adresseEnlevement="..." adresseLivraison="..."
                   dureeEnlevement="180" dureeLivraison="240"/>
      </demandeDeLivraisons>
      <coursiers>
        <coursier id="1" prenom="Marie" nom="Dupont">
          <livraison numero="1"/>
        </coursier>
      </coursiers>
    </planification>

``numero`` est la position de la livraison dans <demandeDeLivraisons>, à
partir de 1 : c'est aussi l'id que le parseur lui redonne à l'import.

Les tournées ne sont ni enregistrées ni recalculées à l'import : chaque
coursier retrouve ses livraisons, avec une tournée à None, et il faut
relancer le calcul des tournées.
"""

import xml.etree.ElementTree as ET

from coursier.coursier import Coursier
from erreurs import (
    FichierCarteInvalide,
    FichierLivraisonsInvalide,
    FichierSauvegardeInvalide,
    LivraisonsNonChargees,
)
from livraisons.parseur_livraisons import lire_demande
from planification.planification import Planification
from routeGraph.routeGraph import RouteGraph

RACINE = "planification"


# --- Export --------------------------------------------------------------------


def _heure(secondes: int) -> str:
    """Convertit des secondes après minuit en heure texte, au format
    HH:MM:SS accepté par le parseur (28800 -> '8:0:0')."""
    return f"{secondes // 3600}:{secondes % 3600 // 60}:{secondes % 60}"


def exporter(p: Planification) -> bytes:
    """Renvoie la planification `p` (carte, demande, coursiers et leurs
    livraisons) sous forme de fichier XML (octets UTF-8).

    Raises:
        LivraisonsNonChargees: aucune demande chargée.
    """
    if p.demande is None:
        raise LivraisonsNonChargees()
    racine = ET.Element(RACINE)

    reseau = ET.SubElement(racine, "reseau")
    for node in p.carte.nodes.values():
        ET.SubElement(reseau, "noeud", {
            "id": str(node.id),
            "latitude": str(node.latitude),
            "longitude": str(node.longitude),
        })
    for edges in p.carte.adjacency.values():
        for edge in edges:
            ET.SubElement(reseau, "troncon", {
                "origine": str(edge.origin),
                "destination": str(edge.destination),
                "longueur": str(edge.length),
                "nomRue": edge.street_name,
            })

    demande = ET.SubElement(racine, "demandeDeLivraisons")
    ET.SubElement(demande, "entrepot", {
        "adresse": str(p.demande.adresse_entrepot),
        "heureDepart": _heure(p.demande.heure_depart),
    })
    numeros = {}  # id de livraison -> position dans le fichier (à partir de 1)
    for numero, livraison in enumerate(p.demande.livraisons, start=1):
        numeros[livraison.id] = numero
        ET.SubElement(demande, "livraison", {
            "adresseEnlevement": str(livraison.adresse_enlevement),
            "adresseLivraison": str(livraison.adresse_livraison),
            "dureeEnlevement": str(livraison.duree_enlevement),
            "dureeLivraison": str(livraison.duree_livraison),
        })

    coursiers = ET.SubElement(racine, "coursiers")
    for coursier in p.coursiers.values():
        element = ET.SubElement(coursiers, "coursier", {
            "id": str(coursier.id),
            "prenom": coursier.prenom,
            "nom": coursier.nom,
        })
        for livraison in coursier.livraisons:
            ET.SubElement(element, "livraison", {"numero": str(numeros[livraison.id])})

    ET.indent(racine)
    return ET.tostring(racine, encoding="utf-8", xml_declaration=True)


# --- Import --------------------------------------------------------------------


def _enfant(parent: ET.Element, tag: str) -> ET.Element:
    """Renvoie le premier enfant <tag> de `parent`, ou lève
    FichierSauvegardeInvalide s'il est absent."""
    element = parent.find(tag)
    if element is None:
        raise FichierSauvegardeInvalide(f"Élément <{tag}> manquant")
    return element


def _attribut(element: ET.Element, nom: str, contexte: str) -> str:
    """Renvoie l'attribut obligatoire `nom` de `element`, ou lève
    FichierSauvegardeInvalide (`contexte` situe l'élément dans le message)."""
    valeur = element.get(nom)
    if valeur is None:
        raise FichierSauvegardeInvalide(f"{contexte} : attribut '{nom}' manquant")
    return valeur


def _entier(element: ET.Element, nom: str, contexte: str) -> int:
    """Renvoie l'attribut `nom` de `element` converti en entier d'au moins 1
    (ids et numéros), ou lève FichierSauvegardeInvalide."""
    valeur = _attribut(element, nom, contexte)
    if not valeur.isdecimal() or int(valeur) < 1:
        raise FichierSauvegardeInvalide(
            f"{contexte} : '{nom}' doit être un entier au moins égal à 1, reçu '{valeur}'"
        )
    return int(valeur)


def _lire_coursiers(element: ET.Element | None, p: Planification):
    """Ajoute à la planification `p` (dont la demande est déjà chargée) les
    coursiers de l'élément <coursiers> (None = aucun coursier).

    Raises:
        FichierSauvegardeInvalide: id en double, attribut manquant ou
            numéro de livraison inexistant.
    """
    if element is None:
        return
    livraisons_demande = p.demande.livraisons
    for index, el in enumerate(element.findall("coursier"), start=1):
        contexte = f"Coursier {index}"
        id_coursier = _entier(el, "id", contexte)
        if id_coursier in p.coursiers:
            raise FichierSauvegardeInvalide(f"{contexte} : id {id_coursier} en double")

        livraisons = []
        for el_livraison in el.findall("livraison"):
            numero = _entier(el_livraison, "numero", contexte)
            if numero > len(livraisons_demande):
                raise FichierSauvegardeInvalide(
                    f"{contexte} : livraison n°{numero} inexistante "
                    f"(la demande en contient {len(livraisons_demande)})"
                )
            livraison = livraisons_demande[numero - 1]
            if livraison not in livraisons:  # doublons ignorés, comme assignLivraisons
                livraisons.append(livraison)

        p.coursiers[id_coursier] = Coursier(
            id=id_coursier,
            prenom=_attribut(el, "prenom", contexte),
            nom=_attribut(el, "nom", contexte),
            livraisons=livraisons,
        )


def importer(contenu: bytes) -> Planification:
    """Construit et renvoie une nouvelle planification depuis le contenu
    d'un fichier de sauvegarde (sans tournées : voir l'en-tête du module).
    Ne modifie rien d'existant : c'est à l'appelant de la mettre en place.

    Raises:
        FichierSauvegardeInvalide: XML mal formé, élément ou attribut manquant
            ou invalide (le message indique s'il vient de la carte ou de la
            demande).
        AdressesInconnues: une adresse de la demande n'est pas sur la carte.
    """
    try:
        racine = ET.fromstring(contenu)
    except ET.ParseError as e:
        raise FichierSauvegardeInvalide(f"XML mal formé : {e}") from e
    if racine.tag != RACINE:
        raise FichierSauvegardeInvalide(
            f"Ce n'est pas une sauvegarde de planification : racine attendue "
            f"'<{RACINE}>', reçue '<{racine.tag}>'"
        )

    carte = RouteGraph()
    try:
        carte.construct_from_element(_enfant(racine, "reseau"))
    except FichierCarteInvalide as e:
        raise FichierSauvegardeInvalide(f"Carte : {e.message}") from e
    p = Planification(carte)

    try:
        demande = lire_demande(_enfant(racine, "demandeDeLivraisons"))
    except FichierLivraisonsInvalide as e:
        raise FichierSauvegardeInvalide(f"Demande : {e.message}") from e
    p.verifier_adresses(demande)
    p.demande = demande

    _lire_coursiers(racine.find("coursiers"), p)
    return p
