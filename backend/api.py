import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Annotated

from coursier.coursier import Coursier
from erreurs import (
    AdressesInconnues,
    CarteNonChargee,
    ErreurMetier,
    LivraisonIncoherente,
    LivraisonsInconnues,
    LivraisonsNonChargees,
)
from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from geolocalisation.geolocalisation import PointGeocode, geocoder, node_de_adresse
from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
from planification.planification import Planification
from pydantic import BaseModel, Field, StringConstraints
from routeGraph.routeGraph import Node, RouteGraph
from sauvegarde import sauvegarde
from starlette.exceptions import HTTPException as StarletteHTTPException
from tournee.tournee import Passage

logger = logging.getLogger(__name__)

app = FastAPI()


# --- Gestion des erreurs -----------------------------------------------------
# Toutes les erreurs sont renvoyées au même format JSON :
#     {"erreur": {"code": "...", "message": "...", "details": {...}}}
# (voir erreurs.py et le README).


def reponse_erreur(
    status: int, code: str, message: str, details: dict | None = None
) -> JSONResponse:
    """Construit une réponse d'erreur au format commun.

    Args:
        status: code HTTP de la réponse.
        code: code métier de l'erreur (ex : "CARTE_NON_CHARGEE").
        message: texte affichable à l'utilisateur.
        details: données complémentaires (dict vide si None).

    Returns:
        La réponse JSON {"erreur": {...}}.
    """
    return JSONResponse(
        status_code=status,
        content={
            "erreur": {"code": code, "message": message, "details": details or {}}
        },
    )


@app.exception_handler(ErreurMetier)
async def gerer_erreur_metier(request: Request, e: ErreurMetier):
    """Erreur prévue (fichier invalide, données manquantes...) : renvoie la
    réponse JSON avec le code HTTP et le code métier portés par l'erreur `e`."""
    return reponse_erreur(e.status, e.code, e.message, e.details)


@app.exception_handler(RequestValidationError)
async def gerer_requete_invalide(request: Request, e: RequestValidationError):
    """Requête mal construite par le client (ex : champ `file` absent) :
    renvoie une réponse 422 avec la liste des erreurs de validation de `e`."""
    return reponse_erreur(
        422, "REQUETE_INVALIDE", "Requête invalide", {"erreurs": e.errors()}
    )


@app.exception_handler(StarletteHTTPException)
async def gerer_http(request: Request, e: StarletteHTTPException):
    """Erreurs HTTP de FastAPI lui-même (404 route inconnue, 405...) :
    renvoyées au format commun, avec le code "HTTP_<status>"."""
    return reponse_erreur(e.status_code, f"HTTP_{e.status_code}", str(e.detail))


# Erreur NON prévue = bug. On la rattrape dans un middleware (et non avec
# un exception_handler(Exception)) pour que la réponse 500 passe encore par
# le middleware CORS : sinon le navigateur la bloque et le frontend ne peut
# pas lire le message. Ce middleware doit donc être déclaré AVANT le CORS.
@app.middleware("http")
async def intercepter_bugs(request: Request, call_next):
    """Passe la requête à la suite de l'application (`call_next`) et renvoie
    sa réponse ; si une exception inattendue remonte, la journalise et
    renvoie une erreur 500 au format commun."""
    try:
        return await call_next(request)
    except Exception:
        logger.exception(
            "Erreur inattendue sur %s %s", request.method, request.url.path
        )
        return reponse_erreur(500, "ERREUR_INTERNE", "Erreur interne du serveur")


# Autorise le frontend Vite (dev) à appeler l'API.
# Déclaré APRÈS intercepter_bugs : le dernier middleware déclaré est le plus
# externe, donc le CORS ajoute bien ses en-têtes aux réponses 500.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- État ----------------------------------------------------------------------

# Une seule planification, gardée en mémoire entre les appels.
# None tant qu'aucune carte n'a été uploadée.
planification: Planification | None = None
current_coursier_id = 1  # l'id du coursier pour être sûr d'éviter les conflits


def lire_upload(file: UploadFile, charger):
    """Copie le fichier uploadé dans un fichier temporaire, le passe à
    `charger(chemin)` puis supprime le fichier temporaire.
    Les erreurs de `charger` remontent telles quelles (voir gestionnaires).

    Args:
        file: le fichier reçu par la route.
        charger: fonction qui lit un fichier à partir de son chemin.

    Returns:
        Ce que renvoie `charger`.
    """
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
    try:
        return charger(Path(tmp.name))
    finally:
        os.remove(tmp.name)


def charger_carte(chemin: Path) -> RouteGraph:
    """Construit la carte décrite par le fichier XML `chemin`.

    Returns:
        La carte (RouteGraph).

    Raises:
        FichierCarteInvalide: le fichier n'est pas une carte valide.
    """
    carte = RouteGraph()
    carte.construct_from_xml(chemin)
    return carte


def planification_avec_carte() -> Planification:
    """Renvoie la planification en mémoire.

    Raises:
        CarteNonChargee: aucune carte n'a encore été uploadée.
    """
    if planification is None:
        raise CarteNonChargee()
    return planification


def demande_chargee(p: Planification) -> DemandeLivraisons:
    """Renvoie la demande de livraisons chargée dans la planification `p`.

    Raises:
        LivraisonsNonChargees: aucune demande n'a encore été uploadée.
    """
    if p.demande is None:
        raise LivraisonsNonChargees()
    return p.demande


# --- Routes ----------------------------------------------------------------------


AdresseTexte = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    Query(description="Adresse à géocoder"),
]


class AssignationAutomatique(BaseModel):
    """Corps de POST /api/automatic_assign.

    coursiers : les coursiers du front (identifiés par leur id).
    assignees : livraisons déjà assignées à la main, id de coursier -> ids de livraisons.
    """

    coursiers: list[Coursier]
    assignees: dict[int, list[int]] = Field(default_factory=dict)


@app.get("/api/geocode", response_model=PointGeocode)
def geocode(adresse: AdresseTexte):
    """Renvoie les coordonnées de l'adresse texte `adresse`, via Nominatim
    (OpenStreetMap)."""
    return geocoder(adresse)


@app.get("/api/geocode-node", response_model=Node)
def geocode_node(adresse: AdresseTexte):
    """Renvoie l'intersection (Node) de la carte chargée la plus proche de
    l'adresse texte `adresse` (ex. pour l'afficher sur la carte, puis l'utiliser comme adresse
    d'enlèvement ou de livraison dans addNewDelivery)."""
    return node_de_adresse(adresse, planification_avec_carte().carte.nodes)


# Pas d'async : la lecture du XML bloque, et dans une route async elle
# figerait tout le serveur. En def, FastAPI la lance dans un thread à part.
@app.post("/api/upload-carte")
def upload_carte(file: UploadFile = File(...)):
    """Charge la carte du fichier XML `file`. Les livraisons et les coursiers
    déjà chargés sont oubliés. Si la carte est invalide, l'ancienne est
    conservée.

    Returns:
        Le nombre d'intersections et de tronçons de la carte.
    """
    global planification
    carte = lire_upload(file, charger_carte)
    planification = Planification(carte)
    return {"intersections": carte.node_count, "troncons": carte.edge_count}


@app.post("/api/upload-livraisons", response_model=DemandeLivraisons)
def upload_livraisons(file: UploadFile = File(...)):
    """Charge la demande de livraisons du fichier XML `file` sur la carte
    déjà chargée et la renvoie. Si le fichier est invalide, plus aucune
    livraison n'est chargée."""
    p = planification_avec_carte()
    # charger_demandes vérifie le format ET que les adresses sont sur la carte
    return lire_upload(file, p.charger_demandes)


@app.get("/api/demande", response_model=DemandeLivraisons)
async def get_demande():
    """Retourne la demande de livraisons chargée."""
    p = planification_avec_carte()
    return demande_chargee(p)


@app.get("/api/route-graph")
async def get_route_graph():
    """Renvoie la carte chargée (intersections et tronçons)."""
    return planification_avec_carte().carte


@app.get("/api/tournee", response_model=list[Coursier])
async def get_tournee():
    """Renvoie tous les coursiers avec leur tournée. La tournée est calculée
    lors de l'assignation (assignLivraisons) ; elle vaut null pour un coursier
    sans livraison."""
    p = planification_avec_carte()
    demande_chargee(p)
    return list(p.coursiers.values())


@app.get("/api/points-non-assignes", response_model=list[Passage])
async def get_points_non_assignes():
    """Enlèvements et livraisons qu'aucun coursier n'a (à afficher en gris)."""
    return planification_avec_carte().points_non_assignes()


@app.get("/api/points-livraisons", response_model=list[Passage])
async def get_points_livraisons():
    """Enlèvements et livraisons de toute la demande, assignés ou non (ex.
    après un import, pour tout afficher en gris avant le calcul)."""
    return planification_avec_carte().points_livraisons()


@app.post("/api/add-coursiers", response_model=list[Coursier])
async def add_coursier(coursiers: list[Coursier]):
    """Ajoute les `coursiers` reçus (sans id) à ceux qui existent déjà et
    les renvoie avec l'id qui leur a été attribué. Les ids continuent
    depuis le dernier attribué (le compteur n'est jamais remis à 1)."""
    global current_coursier_id
    p = planification_avec_carte()
    for coursier in coursiers:
        coursier.id = current_coursier_id
        current_coursier_id += 1
        p.coursiers[coursier.id] = coursier
    return coursiers


@app.get("/api/coursiers", response_model=list[Coursier])
async def get_coursiers():
    """Retourne la liste des coursiers de la planification."""
    return list(planification_avec_carte().coursiers.values())


@app.get("/api/coursiers/{id}", response_model=Coursier)
def getCoursierById(id: int):
    """Retourne le coursier correspondant à l'id donné."""
    return planification_avec_carte().coursier(id)  # CoursierInconnu -> 404

@app.delete("/api/coursiers/{id}")
def supprimer_coursier(id: int):
    """Supprime le coursier d'id `id` et libère ses livraisons."""
    planification_avec_carte().supprimer_coursier(id)


def livraisons_par_ids(demande: DemandeLivraisons, ids: list[int]) -> list[Livraison]:
    """Renvoie les livraisons de `demande` correspondant aux `ids` (doublons
    retirés, ordre gardé).

    Raises:
        LivraisonsInconnues: un id n'existe pas dans la demande.
    """
    par_id = {l.id: l for l in demande.livraisons}
    inconnues = [i for i in ids if i not in par_id]
    if inconnues:
        raise LivraisonsInconnues(inconnues)
    # dict.fromkeys : retire les doublons en gardant l'ordre.
    return [par_id[i] for i in dict.fromkeys(ids)]


@app.post("/api/coursiers/{id}/assignLivraisons", response_model=Coursier)
def assignLivraisonsToCoursier(id: int, livraisons: list[int]):
    """Assigne les `livraisons` (par leurs ids, ex. [1, 3]) au coursier
    d'id `id`, calcule sa tournée et renvoie le coursier mis à jour.

    La liste remplace les livraisons qu'il avait avant ; une liste vide le
    laisse sans livraison ni tournée. En cas d'erreur, le coursier n'est pas
    modifié.
    """
    p = planification_avec_carte()
    coursier = p.coursier(id)
    demande = demande_chargee(p)

    # On vérifie tous les ids avant de toucher au coursier.
    nouvelles = livraisons_par_ids(demande, livraisons)

    anciennes, ancienne_tournee = coursier.livraisons, coursier.tournee
    coursier.livraisons = nouvelles

    if not coursier.livraisons:
        coursier.tournee = None
        return coursier
    try:
        p.calculer_tournee(id)
    except Exception:
        # Quelle que soit l'erreur (tournée impossible, bug...), on remet le
        # coursier dans son état d'avant, puis on laisse l'erreur remonter
        # jusqu'aux gestionnaires d'erreurs.
        coursier.livraisons, coursier.tournee = anciennes, ancienne_tournee
        raise
    return coursier


@app.post("/api/coursiers/{id}/assignLivraisonsSansTournee", response_model=Coursier)
def assignLivraisonsSansTournee(id: int, livraisons: list[int]):
    """Comme assignLivraisons (mêmes paramètres, renvoie le coursier), mais
    sans calculer la tournée (ex. avant un export, où seules les
    assignations comptent).

    La liste remplace les livraisons qu'il avait avant. Si ce sont les mêmes
    livraisons, sa tournée est gardée (sinon un export effacerait les tournées
    calculées) ; sinon elle est remise à null. En cas d'erreur, le coursier
    n'est pas modifié.
    """
    p = planification_avec_carte()
    coursier = p.coursier(id)
    demande = demande_chargee(p)
    coursier.remplacer_livraisons(livraisons_par_ids(demande, livraisons))
    return coursier


@app.post("/api/automatic_assign", response_model=list[Coursier])
def automatic_assign(corps: AssignationAutomatique):
    """Assigne automatiquement les livraisons de la demande.

    Les livraisons de `assignees` (id de coursier -> ids de livraisons) sont
    d'abord assignées telles quelles. Les autres livraisons sont réparties
    entre les coursiers de `coursiers` pour que le dernier rentre le plus tôt
    possible. Renvoie tous les coursiers avec leurs livraisons ; les tournées
    modifiées sont remises à null, à calculer ensuite."""
    p = planification_avec_carte()
    p.assigner_automatiquement([c.id for c in corps.coursiers], corps.assignees)
    return list(p.coursiers.values())


@app.delete("/api/deleteAllLivraisonsForCoursiers")
def deleteAllLivraisons():
    """Retire les livraisons (et donc la tournée) de tous les coursiers."""
    p = planification_avec_carte()
    for coursier in p.coursiers.values():
        coursier.livraisons = []
        coursier.tournee = None


@app.post("/api/addNewDelivery")
def addNewDelivery(
    adresse_enlevement: int,
    adresse_livraison: int,
    duree_enlevement: int = Query(ge=0),
    duree_livraison: int = Query(ge=0),
):
    """Ajoute une nouvelle livraison à la demande chargée (elle n'est assignée
    à aucun coursier) et renvoie la demande complétée.

    Args:
        adresse_enlevement, adresse_livraison: ids d'intersections de la
            carte, différents entre eux et de l'entrepôt.
        duree_enlevement, duree_livraison: temps sur place, en secondes (>= 0).

    Raises:
        AdressesInconnues: une adresse n'existe pas sur la carte.
        LivraisonIncoherente: adresses identiques ou à l'entrepôt.
    """
    p = planification_avec_carte()
    demande = demande_chargee(p)
    inconnues = [a for a in (adresse_enlevement, adresse_livraison) if a not in p.carte]
    if inconnues:
        raise AdressesInconnues(inconnues)
    if adresse_enlevement == adresse_livraison:
        raise LivraisonIncoherente(
            "L'adresse d'enlèvement et l'adresse de livraison doivent être différentes"
        )
    if demande.adresse_entrepot in (adresse_enlevement, adresse_livraison):
        raise LivraisonIncoherente(
            "L'enlèvement et la livraison ne peuvent pas être à l'adresse de l'entrepôt"
        )
    livraison = Livraison(
        # max + 1 (et non nombre + 1) : reste unique même si des ids manquent.
        id=max((l.id for l in demande.livraisons), default=0) + 1,
        adresse_enlevement=adresse_enlevement,
        adresse_livraison=adresse_livraison,
        duree_enlevement=duree_enlevement,
        duree_livraison=duree_livraison,
    )
    demande.livraisons.append(livraison)
    return demande

@app.delete("/api/livraisons/{id}", response_model=DemandeLivraisons)
def supprimer_livraison(id: int):
    """Supprime la livraison d'id `id` (sans supprimer son coursier ni la
    carte) et renvoie la demande mise à jour."""
    return planification_avec_carte().supprimer_livraison(id)

# --- Sauvegarde / import d'une planification (voir sauvegarde/sauvegarde.py) ---


@app.get("/api/exporterPlanification")
def exporter_planification():
    """Renvoie la planification (carte, demande, coursiers et leurs
    livraisons) en fichier XML à télécharger. Les tournées n'y sont pas."""
    contenu = sauvegarde.exporter(planification_avec_carte())
    return Response(
        content=contenu,
        media_type="application/xml",
        headers={"Content-Disposition": 'attachment; filename="planification.xml"'},
    )


@app.post("/api/importerPlanification")
def importer_planification(file: UploadFile = File(...)):
    """Remplace tout (carte, demande, coursiers) par la planification du
    fichier de sauvegarde `file`. Les coursiers retrouvent leurs livraisons
    mais pas leur tournée (null) : il faut relancer le calcul. Pas besoin de
    carte chargée avant. Si le fichier est refusé, la planification actuelle
    n'est pas modifiée.

    Returns:
        Le nombre d'intersections, de tronçons, de livraisons et de coursiers
        importés.
    """
    global planification, current_coursier_id
    nouvelle = sauvegarde.importer(file.file.read())
    planification = nouvelle
    # Les prochains coursiers ajoutés ne doivent pas reprendre l'id d'un
    # coursier importé (sinon add-coursiers l'écraserait).
    current_coursier_id = max(
        current_coursier_id, max(nouvelle.coursiers, default=0) + 1
    )
    if nouvelle.demande is None:
        raise LivraisonsNonChargees()
    return {
        "intersections": nouvelle.carte.node_count,
        "troncons": nouvelle.carte.edge_count,
        "livraisons": len(nouvelle.demande.livraisons),
        "coursiers": len(nouvelle.coursiers),
    }
