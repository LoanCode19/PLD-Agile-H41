"""Tests de l'API : upload de la carte et des livraisons, calcul de la tournée."""

import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
from geolocalisation import geolocalisation

RESSOURCES = Path(__file__).resolve().parent.parent.parent / "ressources"
PETIT_PLAN = RESSOURCES / "petitPlan.xml"
DEMANDE_PETIT1 = RESSOURCES / "demandePetit1.xml"  # sur petitPlan
DEMANDE_GRAND9 = RESSOURCES / "demandeGrand9.xml"  # sur grandPlan


@pytest.fixture
def client():
    """Un client sur une API vide (aucune carte, aucune livraison)."""
    api.planification = None
    api.current_coursier_id = 1
    yield TestClient(api.app)
    api.planification = None
    api.current_coursier_id = 1


def upload(client, url, chemin: Path):
    with chemin.open("rb") as f:
        return client.post(url, files={"file": (chemin.name, f, "text/xml")})


def upload_texte(client, url, contenu: str):
    return client.post(url, files={"file": ("fichier.xml", contenu.encode(), "text/xml")})


def erreur(reponse, status: int, code: str) -> dict:
    """Vérifie qu'une réponse est une erreur au format commun et la renvoie."""
    assert reponse.status_code == status, reponse.text
    corps = reponse.json()["erreur"]
    assert corps["code"] == code
    assert isinstance(corps["message"], str) and corps["message"]
    assert isinstance(corps["details"], dict)
    return corps


@pytest.fixture
def client_avec_carte(client):
    assert upload(client, "/api/upload-carte", PETIT_PLAN).status_code == 200
    return client


def ajouter_coursier(client):
    """Crée le coursier 1 (une planification démarre sans coursier)."""
    reponse = client.post("/api/add-coursiers", json=[{"prenom": "Marie", "nom": "Dupont"}])
    assert reponse.status_code == 200
    return client


@pytest.fixture
def client_avec_livraisons(client_avec_carte):
    reponse = upload(client_avec_carte, "/api/upload-livraisons", DEMANDE_PETIT1)
    assert reponse.status_code == 200
    return client_avec_carte


class TestSansDonnees:
    def test_tournee_sans_carte(self, client):
        erreur(client.get("/api/tournee"), 409, "CARTE_NON_CHARGEE")

    def test_route_graph_sans_carte(self, client):
        erreur(client.get("/api/route-graph"), 409, "CARTE_NON_CHARGEE")

    def test_livraisons_sans_carte(self, client):
        reponse = upload(client, "/api/upload-livraisons", DEMANDE_PETIT1)
        erreur(reponse, 409, "CARTE_NON_CHARGEE")


class TestUploadCarte:
    def test_carte_valide(self, client):
        reponse = upload(client, "/api/upload-carte", PETIT_PLAN)
        assert reponse.status_code == 200
        assert reponse.json()["intersections"] > 0
        assert reponse.json()["troncons"] > 0
        assert client.get("/api/route-graph").status_code == 200

    def test_xml_mal_forme(self, client):
        reponse = upload_texte(client, "/api/upload-carte", "pas du xml")
        assert "XML mal formé" in erreur(reponse, 400, "CARTE_INVALIDE")["message"]
        assert api.planification is None

    def test_fichier_de_livraisons_a_la_place_de_la_carte(self, client):
        reponse = upload(client, "/api/upload-carte", DEMANDE_PETIT1)
        erreur(reponse, 400, "CARTE_INVALIDE")
        assert api.planification is None

    def test_carte_invalide_garde_l_ancienne(self, client_avec_livraisons):
        reponse = upload_texte(client_avec_livraisons, "/api/upload-carte", "pas du xml")
        erreur(reponse, 400, "CARTE_INVALIDE")
        assert client_avec_livraisons.get("/api/tournee").status_code == 200

    def test_nouvelle_carte_oublie_les_livraisons(self, client_avec_livraisons):
        upload(client_avec_livraisons, "/api/upload-carte", PETIT_PLAN)
        erreur(client_avec_livraisons.get("/api/tournee"), 409, "LIVRAISONS_NON_CHARGEES")

    def test_n_ecrit_rien_dans_ressources(self, client):
        avant = sorted(p.name for p in RESSOURCES.iterdir())
        with PETIT_PLAN.open("rb") as f:
            client.post("/api/upload-carte", files={"file": ("../nouveau.xml", f, "text/xml")})
        assert sorted(p.name for p in RESSOURCES.iterdir()) == avant
        assert not (RESSOURCES.parent / "nouveau.xml").exists()


class TestUploadLivraisons:
    def test_livraisons_valides(self, client_avec_carte):
        reponse = upload(client_avec_carte, "/api/upload-livraisons", DEMANDE_PETIT1)
        assert reponse.status_code == 200
        data = reponse.json()
        assert data["heure_depart"] == 8 * 3600
        assert len(data["livraisons"]) == 1

    def test_xml_mal_forme(self, client_avec_carte):
        reponse = upload_texte(client_avec_carte, "/api/upload-livraisons", "pas du xml")
        erreur(reponse, 400, "LIVRAISONS_INVALIDES")

    def test_adresses_absentes_de_la_carte(self, client_avec_carte):
        reponse = upload(client_avec_carte, "/api/upload-livraisons", DEMANDE_GRAND9)
        corps = erreur(reponse, 400, "ADRESSES_INCONNUES")
        assert "absentes de la carte" in corps["message"]
        assert corps["details"]["adresses"]

    def test_fichier_invalide_oublie_les_anciennes_livraisons(self, client_avec_livraisons):
        upload_texte(client_avec_livraisons, "/api/upload-livraisons", "pas du xml")
        erreur(client_avec_livraisons.get("/api/tournee"), 409, "LIVRAISONS_NON_CHARGEES")


class TestTournee:
    def test_tournee_sans_livraisons(self, client_avec_carte):
        erreur(client_avec_carte.get("/api/tournee"), 409, "LIVRAISONS_NON_CHARGEES")

    def test_tournee_calculee_apres_assignation(self, client_avec_livraisons):
        client = client_avec_livraisons
        client.post("/api/add-coursiers", json=[{"prenom": "Marie", "nom": "Dupont"}])
        assert client.post("/api/coursiers/1/assignLivraisons", json=[1]).status_code == 200

        reponse = client.get("/api/tournee")
        assert reponse.status_code == 200
        coursiers = reponse.json()
        assert [c["id"] for c in coursiers] == [1]
        chemin = coursiers[0]["tournee"]["chemin"]
        entrepot = 342873658  # adresse de l'entrepôt dans demandePetit1.xml
        assert chemin[0]["adresse"] == entrepot
        assert chemin[-1]["adresse"] == entrepot
        types = [p["type"] for p in chemin]
        assert types.index("enlevement") < types.index("livraison")


    def test_coursier_sans_livraison_a_une_tournee_nulle(self, client_avec_livraisons):
        ajouter_coursier(client_avec_livraisons)
        coursiers = client_avec_livraisons.get("/api/tournee").json()
        assert [c["tournee"] for c in coursiers] == [None]

    def test_points_non_assignes(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        points = client.get("/api/points-non-assignes").json()
        assert [(p["type"], p["livraison"]["id"]) for p in points] == [
            ("enlevement", 1), ("livraison", 1)]
        assert all(p["latitude"] and p["longitude"] for p in points)

        client.post("/api/coursiers/1/assignLivraisons", json=[1])
        assert client.get("/api/points-non-assignes").json() == []

    def test_points_non_assignes_sans_livraisons(self, client_avec_carte):
        erreur(client_avec_carte.get("/api/points-non-assignes"), 409, "LIVRAISONS_NON_CHARGEES")

    def test_points_livraisons_inclut_les_assignees(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        client.post("/api/coursiers/1/assignLivraisonsSansTournee", json=[1])
        points = client.get("/api/points-livraisons").json()
        assert [(p["type"], p["livraison"]["id"]) for p in points] == [
            ("enlevement", 1), ("livraison", 1)]
        assert all(p["latitude"] and p["longitude"] for p in points)

    def test_points_livraisons_sans_livraisons(self, client_avec_carte):
        erreur(client_avec_carte.get("/api/points-livraisons"), 409, "LIVRAISONS_NON_CHARGEES")


class TestLecture:
    """Routes de lecture utilisées par le frontend pour l'affichage."""

    def test_demande_chargee(self, client_avec_livraisons):
        reponse = client_avec_livraisons.get("/api/demande")
        assert reponse.status_code == 200
        demande = reponse.json()
        assert demande["adresse_entrepot"] == 342873658  # demandePetit1.xml
        assert demande["heure_depart"] == 8 * 3600
        assert [l["id"] for l in demande["livraisons"]] == [1]

    def test_demande_sans_livraisons(self, client_avec_carte):
        erreur(client_avec_carte.get("/api/demande"), 409, "LIVRAISONS_NON_CHARGEES")

    def test_coursier_par_id(self, client_avec_carte):
        ajouter_coursier(client_avec_carte)
        reponse = client_avec_carte.get("/api/coursiers/1")
        assert reponse.status_code == 200
        assert (reponse.json()["prenom"], reponse.json()["nom"]) == ("Marie", "Dupont")

    def test_retirer_toutes_les_livraisons_garde_la_demande(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        assert client.post("/api/coursiers/1/assignLivraisons", json=[1]).status_code == 200

        assert client.delete("/api/deleteAllLivraisonsForCoursiers").status_code == 200

        coursier = client.get("/api/coursiers/1").json()
        assert coursier["livraisons"] == [] and coursier["tournee"] is None
        # La demande n'est pas effacée : la livraison redevient non assignée.
        assert len(client.get("/api/demande").json()["livraisons"]) == 1
        assert len(client.get("/api/points-non-assignes").json()) == 2


class TestAssignation:
    def test_coursier_inconnu(self, client_avec_livraisons):
        reponse = client_avec_livraisons.post("/api/coursiers/42/assignLivraisons", json=[1])
        assert erreur(reponse, 404, "COURSIER_INCONNU")["details"] == {"coursier": 42}
        erreur(client_avec_livraisons.get("/api/coursiers/42"), 404, "COURSIER_INCONNU")

    def test_livraison_inconnue(self, client_avec_livraisons):
        ajouter_coursier(client_avec_livraisons)
        reponse = client_avec_livraisons.post("/api/coursiers/1/assignLivraisons", json=[1, 99])
        assert erreur(reponse, 404, "LIVRAISONS_INCONNUES")["details"] == {"livraisons": [99]}

    def test_sans_livraisons_chargees(self, client_avec_carte):
        ajouter_coursier(client_avec_carte)
        reponse = client_avec_carte.post("/api/coursiers/1/assignLivraisons", json=[1])
        erreur(reponse, 409, "LIVRAISONS_NON_CHARGEES")

    def test_tournee_impossible_remet_le_coursier_dans_son_etat(self, client_avec_livraisons, monkeypatch):
        from erreurs import TourneeImpossible

        def impossible(self, id):
            raise TourneeImpossible("arrêts inaccessibles")
        monkeypatch.setattr(api.Planification, "calculer_tournee", impossible)
        ajouter_coursier(client_avec_livraisons)
        reponse = client_avec_livraisons.post("/api/coursiers/1/assignLivraisons", json=[1])
        erreur(reponse, 422, "TOURNEE_IMPOSSIBLE")
        assert api.planification.coursiers[1].livraisons == []


class TestAssignationSansTournee:
    def test_assigne_sans_calculer_la_tournee(self, client_avec_livraisons, monkeypatch):
        def interdit(self, id):
            raise AssertionError("la tournée ne doit pas être calculée")
        monkeypatch.setattr(api.Planification, "calculer_tournee", interdit)
        ajouter_coursier(client_avec_livraisons)
        reponse = client_avec_livraisons.post(
            "/api/coursiers/1/assignLivraisonsSansTournee", json=[1, 1])
        assert reponse.status_code == 200
        assert [l["id"] for l in reponse.json()["livraisons"]] == [1]
        assert reponse.json()["tournee"] is None

    def test_garde_la_tournee_si_memes_livraisons(self, client_avec_livraisons):
        # Cas de l'export : les tournées calculées doivent survivre.
        client = ajouter_coursier(client_avec_livraisons)
        client.post("/api/coursiers/1/assignLivraisons", json=[1])
        assert api.planification.coursiers[1].tournee is not None
        client.post("/api/coursiers/1/assignLivraisonsSansTournee", json=[1])
        assert api.planification.coursiers[1].tournee is not None

    def test_remet_la_tournee_a_null_si_livraisons_changent(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        client.post("/api/coursiers/1/assignLivraisons", json=[1])
        client.post("/api/coursiers/1/assignLivraisonsSansTournee", json=[])
        assert api.planification.coursiers[1].livraisons == []
        assert api.planification.coursiers[1].tournee is None

    def test_coursier_inconnu(self, client_avec_livraisons):
        reponse = client_avec_livraisons.post(
            "/api/coursiers/42/assignLivraisonsSansTournee", json=[1])
        erreur(reponse, 404, "COURSIER_INCONNU")

    def test_livraison_inconnue_ne_modifie_pas_le_coursier(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        client.post("/api/coursiers/1/assignLivraisonsSansTournee", json=[1])
        reponse = client.post("/api/coursiers/1/assignLivraisonsSansTournee", json=[1, 99])
        assert erreur(reponse, 404, "LIVRAISONS_INCONNUES")["details"] == {"livraisons": [99]}
        assert [l.id for l in api.planification.coursiers[1].livraisons] == [1]


class TestAutomaticAssign:
    def test_repartit_les_livraisons_entre_les_coursiers(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        client.post("/api/add-coursiers", json=[{"prenom": "Paul", "nom": "Martin"}])
        reponse = client.post(
            "/api/automatic_assign", json={"coursiers": [{"id": 1}, {"id": 2}]}
        )
        assert reponse.status_code == 200
        coursiers = reponse.json()
        assert [c["id"] for c in coursiers] == [1, 2]
        assert sum(len(c["livraisons"]) for c in coursiers) == 1
        assert all(c["tournee"] is None for c in coursiers)

    def test_aucun_coursier(self, client_avec_livraisons):
        reponse = client_avec_livraisons.post(
            "/api/automatic_assign", json={"coursiers": []}
        )
        erreur(reponse, 400, "AUCUN_COURSIER")

    def test_coursier_inconnu(self, client_avec_livraisons):
        ajouter_coursier(client_avec_livraisons)
        reponse = client_avec_livraisons.post(
            "/api/automatic_assign", json={"coursiers": [{"id": 42}]}
        )
        assert erreur(reponse, 404, "COURSIER_INCONNU")["details"] == {"coursier": 42}

    def test_sans_livraisons_chargees(self, client_avec_carte):
        ajouter_coursier(client_avec_carte)
        reponse = client_avec_carte.post(
            "/api/automatic_assign", json={"coursiers": [{"id": 1}]}
        )
        erreur(reponse, 409, "LIVRAISONS_NON_CHARGEES")

    def test_assignees_invalides_ne_modifient_rien(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        reponse = client.post(
            "/api/automatic_assign",
            json={"coursiers": [{"id": 1}], "assignees": {"1": [1, 99]}},
        )
        assert erreur(reponse, 404, "LIVRAISONS_INCONNUES")["details"] == {"livraisons": [99]}
        assert api.planification.coursiers[1].livraisons == []

    def test_livraison_en_double(self, client_avec_livraisons):
        client = ajouter_coursier(client_avec_livraisons)
        client.post("/api/add-coursiers", json=[{"prenom": "Paul", "nom": "Martin"}])
        reponse = client.post(
            "/api/automatic_assign",
            json={"coursiers": [{"id": 1}, {"id": 2}], "assignees": {"1": [1], "2": [1]}},
        )
        assert erreur(reponse, 400, "LIVRAISON_EN_DOUBLE")["details"] == {"livraisons": [1]}

    @staticmethod
    def planification_de(nb_livraisons, ids_coursiers):
        """Livraisons toutes identiques (2 -> 3) : équilibrer les heures de
        retour revient alors à équilibrer le nombre de livraisons."""
        from coursier.coursier import Coursier
        from livraisons.parseur_livraisons import DemandeLivraisons, Livraison
        from planification.planification import Planification
        from routeGraph.routeGraph import RouteGraph

        carte = RouteGraph()
        for noeud in (1, 2, 3):
            carte.add_node(noeud, 45.0, 4.0)
        for origine, destination in ((1, 2), (2, 3), (3, 1)):
            carte.add_edge(origine, destination, 100)

        p = Planification(carte)
        p.coursiers = {i: Coursier(id=i) for i in ids_coursiers}
        livraisons = [Livraison(i, 2, 3, 60, 60) for i in range(1, nb_livraisons + 1)]
        p.demande = DemandeLivraisons(1, 8 * 3600, livraisons)
        return p

    def test_repartition_equilibree_et_sans_doublon(self):
        p = self.planification_de(10, (1, 2, 3))
        p.assigner_automatiquement([1, 2, 3], {})
        tailles = sorted(len(p.coursiers[i].livraisons) for i in (1, 2, 3))
        assert tailles == [3, 3, 4]
        assigne = [l.id for c in p.coursiers.values() for l in c.livraisons]
        assert sorted(assigne) == list(range(1, 11))

    def test_assignees_appliques_avant_la_repartition(self):
        p = self.planification_de(6, (1, 2))
        p.coursiers[2].tournee = "ancienne"
        p.assigner_automatiquement([1, 2], {2: [1, 2]})
        assert [l.id for l in p.coursiers[2].livraisons][:2] == [1, 2]
        assert p.coursiers[2].tournee is None
        assigne = [l.id for c in p.coursiers.values() for l in c.livraisons]
        assert sorted(assigne) == list(range(1, 7))
        assert len(p.coursiers[1].livraisons) == len(p.coursiers[2].livraisons) == 3

    def test_coursier_absent_de_assignees_est_reinitialise(self):
        p = self.planification_de(4, (1, 2))
        p.coursiers[1].livraisons = [p.demande.livraisons[0]]
        p.assigner_automatiquement([1, 2], {2: [2]})
        assert [l.id for l in p.coursiers[2].livraisons][0] == 2
        assigne = sorted(l.id for c in p.coursiers.values() for l in c.livraisons)
        assert assigne == [1, 2, 3, 4]
        assert len(p.coursiers[1].livraisons) == len(p.coursiers[2].livraisons) == 2

    def test_erreur_ne_modifie_aucun_coursier(self):
        from erreurs import LivraisonsInconnues

        p = self.planification_de(4, (1, 2))
        p.coursiers[1].livraisons = [p.demande.livraisons[0]]
        with pytest.raises(LivraisonsInconnues):
            p.assigner_automatiquement([1, 2], {2: [42]})
        assert [l.id for l in p.coursiers[1].livraisons] == [1]
        assert p.coursiers[2].livraisons == []

    def test_equilibre_le_temps_et_pas_le_nombre(self):
        from livraisons.parseur_livraisons import Livraison

        p = self.planification_de(4, (1, 2))
        p.demande.livraisons[3] = Livraison(4, 2, 3, 1800, 1800)  # 1 h sur place
        p.assigner_automatiquement([1, 2], {})
        ids = sorted([l.id for l in c.livraisons] for c in p.coursiers.values())
        assert ids == [[1, 2, 3], [4]]

    def test_coursier_non_choisi_garde_ses_livraisons(self):
        """Ses livraisons ne sont pas données en double aux coursiers choisis."""
        p = self.planification_de(4, (1, 2))
        p.assigner_automatiquement([1], {2: [3]})
        assert sorted(l.id for l in p.coursiers[1].livraisons) == [1, 2, 4]
        assert [l.id for l in p.coursiers[2].livraisons] == [3]

    def test_arret_inaccessible_ne_modifie_rien(self):
        from erreurs import TourneeImpossible
        from livraisons.parseur_livraisons import Livraison

        p = self.planification_de(2, (1, 2))
        p.carte.add_node(4, 45.0, 4.0)  # aucun tronçon n'y mène
        p.demande.livraisons.append(Livraison(3, 2, 4, 60, 60))
        with pytest.raises(TourneeImpossible):
            p.assigner_automatiquement([1, 2], {1: [1]})
        assert all(c.livraisons == [] for c in p.coursiers.values())

    def test_choix_manuels_gardes_sur_une_vraie_carte(self, client):
        """Grand plan : les choix du front restent, tout le reste est assigné
        une seule fois, et aucune tournée n'est calculée."""
        upload(client, "/api/upload-carte", RESSOURCES / "grandPlan.xml")
        upload(client, "/api/upload-livraisons", DEMANDE_GRAND9)
        client.post("/api/add-coursiers", json=[{"nom": n} for n in "ABC"])
        reponse = client.post(
            "/api/automatic_assign",
            json={
                "coursiers": [{"id": 1}, {"id": 2}, {"id": 3}],
                "assignees": {"1": [2, 5], "3": [7]},
            },
        )
        assert reponse.status_code == 200, reponse.text
        par_coursier = {c["id"]: [l["id"] for l in c["livraisons"]] for c in reponse.json()}
        assert {2, 5} <= set(par_coursier[1])
        assert 7 in par_coursier[3]
        assert sorted(sum(par_coursier.values(), [])) == list(range(1, 10))
        assert all(c["tournee"] is None for c in reponse.json())


class TestAjoutLivraison:
    # Adresses de petitPlan (voir demandePetit1.xml).
    ENTREPOT = 342873658
    A, B = 208769039, 25173820

    def ajouter(self, client, enlevement, livraison):
        return client.post("/api/addNewDelivery", params={
            "adresse_enlevement": enlevement, "adresse_livraison": livraison,
            "duree_enlevement": 60, "duree_livraison": 120,
        })

    def test_ajout_donne_l_id_suivant(self, client_avec_livraisons):
        reponse = self.ajouter(client_avec_livraisons, self.B, self.A)
        assert reponse.status_code == 200
        assert [l["id"] for l in reponse.json()["livraisons"]] == [1, 2]

    def test_meme_adresse_refusee(self, client_avec_livraisons):
        erreur(self.ajouter(client_avec_livraisons, self.A, self.A), 400, "LIVRAISON_INCOHERENTE")
        assert len(api.planification.demande.livraisons) == 1

    def test_adresse_de_l_entrepot_refusee(self, client_avec_livraisons):
        erreur(self.ajouter(client_avec_livraisons, self.ENTREPOT, self.A), 400, "LIVRAISON_INCOHERENTE")
        erreur(self.ajouter(client_avec_livraisons, self.A, self.ENTREPOT), 400, "LIVRAISON_INCOHERENTE")

    def test_id_unique_meme_si_un_id_manque(self, client_avec_livraisons):
        self.ajouter(client_avec_livraisons, self.B, self.A)  # id 2
        del api.planification.demande.livraisons[0]  # il reste la livraison 2
        reponse = self.ajouter(client_avec_livraisons, self.A, self.B)
        assert [l["id"] for l in reponse.json()["livraisons"]] == [2, 3]


class TestSauvegarde:
    def exporter(self, client):
        """Coursier 1 avec la livraison 1, puis export."""
        ajouter_coursier(client)
        client.post("/api/coursiers/1/assignLivraisons", json=[1])
        reponse = client.get("/api/exporterPlanification")
        assert reponse.status_code == 200
        return reponse

    def test_export_est_un_fichier_a_telecharger(self, client_avec_livraisons):
        reponse = self.exporter(client_avec_livraisons)
        assert reponse.headers["content-type"].startswith("application/xml")
        assert "attachment" in reponse.headers["content-disposition"]

    def test_export_sans_livraisons(self, client_avec_carte):
        erreur(client_avec_carte.get("/api/exporterPlanification"), 409, "LIVRAISONS_NON_CHARGEES")

    def test_import_sans_carte_chargee(self, client_avec_livraisons):
        contenu = self.exporter(client_avec_livraisons).text
        api.planification = None  # comme après un redémarrage du serveur

        reponse = upload_texte(client_avec_livraisons, "/api/importerPlanification", contenu)
        assert reponse.status_code == 200
        assert reponse.json()["livraisons"] == 1
        assert reponse.json()["coursiers"] == 1
        coursier = client_avec_livraisons.get("/api/coursiers/1").json()
        assert [l["id"] for l in coursier["livraisons"]] == [1]
        assert coursier["tournee"] is None  # à recalculer

    def test_import_refuse_ne_change_rien(self, client_avec_livraisons):
        avant = api.planification
        reponse = upload_texte(client_avec_livraisons, "/api/importerPlanification", "pas du xml")
        erreur(reponse, 400, "SAUVEGARDE_INVALIDE")
        assert api.planification is avant

    def test_nouveau_coursier_n_ecrase_pas_un_coursier_importe(self, client_avec_livraisons):
        contenu = self.exporter(client_avec_livraisons).text
        api.current_coursier_id = 1  # comme après un redémarrage du serveur
        upload_texte(client_avec_livraisons, "/api/importerPlanification", contenu)

        ajouter_coursier(client_avec_livraisons)
        assert [c["id"] for c in client_avec_livraisons.get("/api/coursiers").json()] == [1, 2]


class TestFormatDesErreurs:
    def test_bug_donne_une_500_lisible_avec_cors(self, client_avec_livraisons, monkeypatch):
        def bug(self, id):
            raise TypeError("bug de programmation")
        monkeypatch.setattr(api.Planification, "calculer_tournee", bug)
        ajouter_coursier(client_avec_livraisons)
        reponse = client_avec_livraisons.post(
            "/api/coursiers/1/assignLivraisons", json=[1],
            headers={"Origin": "http://localhost:5173"},
        )
        corps = erreur(reponse, 500, "ERREUR_INTERNE")
        assert "bug de programmation" not in corps["message"]  # pas de fuite interne
        # sans cet en-tête, le navigateur cacherait la réponse au frontend
        assert reponse.headers["access-control-allow-origin"] == "http://localhost:5173"

    def test_champ_file_absent(self, client):
        corps = erreur(client.post("/api/upload-carte"), 422, "REQUETE_INVALIDE")
        assert corps["details"]["erreurs"]

    def test_route_inconnue(self, client):
        erreur(client.get("/api/nexiste-pas"), 404, "HTTP_404")


class TestGeocode:
    def _mock_reponse(self, payload, status_error=None):
        class ReponseFactice:
            def raise_for_status(self):
                if status_error is not None:
                    raise status_error

            def json(self):
                if isinstance(payload, Exception):
                    raise payload
                return payload

        return ReponseFactice()

    def test_geocode_adresse_valide(self, client, monkeypatch):
        appels = []

        def fake_get(url, params=None, headers=None, timeout=None):
            appels.append((url, params, headers, timeout))
            return self._mock_reponse([
                {
                    "lat": "45.764043",
                    "lon": "4.835659",
                    "display_name": "Lyon, Rhône, France",
                    "type": "city",
                    "importance": 0.85,
                }
            ])

        monkeypatch.setattr(geolocalisation.requests, "get", fake_get)
        reponse = client.get("/api/geocode", params={"adresse": "  Lyon  "})
        assert reponse.status_code == 200
        assert reponse.json() == {
            "latitude": 45.764043,
            "longitude": 4.835659,
            "nom_complet": "Lyon, Rhône, France",
            "type": "city",
            "importance": 0.85,
        }
        assert len(appels) == 1
        url, params, headers, timeout = appels[0]
        assert url == "https://nominatim.openstreetmap.org/search"
        assert params == {"q": "Lyon", "format": "json", "limit": 1}
        assert "User-Agent" in headers and headers["User-Agent"]
        assert timeout == 10

    def test_geocode_sans_carte_chargee_fonctionne(self, client, monkeypatch):
        monkeypatch.setattr(
            geolocalisation.requests,
            "get",
            lambda *a, **kw: self._mock_reponse([{"lat": "45.75", "lon": "4.85"}]),
        )
        reponse = client.get("/api/geocode", params={"adresse": "Place Bellecour"})
        assert reponse.status_code == 200
        assert reponse.json() == {
            "latitude": 45.75,
            "longitude": 4.85,
            "nom_complet": "Place Bellecour",
            "type": "unknown",
            "importance": 0.0,
        }

    def test_geocode_adresse_non_trouvee(self, client, monkeypatch):
        monkeypatch.setattr(
            geolocalisation.requests, "get", lambda *a, **kw: self._mock_reponse([])
        )
        corps = erreur(
            client.get("/api/geocode", params={"adresse": "adresse introuvable"}),
            400,
            "ADRESSE_NON_TROUVEE",
        )
        assert corps["details"] == {"adresse": "adresse introuvable"}

    def test_geocode_parametre_manquant_ou_vide(self, client, monkeypatch):
        def ne_doit_pas_appeler(*a, **kw):
            raise AssertionError("Nominatim ne doit pas être appelé")

        monkeypatch.setattr(geolocalisation.requests, "get", ne_doit_pas_appeler)
        erreur(client.get("/api/geocode"), 422, "REQUETE_INVALIDE")
        erreur(client.get("/api/geocode", params={"adresse": ""}), 422, "REQUETE_INVALIDE")
        erreur(client.get("/api/geocode", params={"adresse": "   "}), 422, "REQUETE_INVALIDE")

    def test_geocode_timeout_osm(self, client, monkeypatch):
        def timeout(*a, **kw):
            raise geolocalisation.requests.exceptions.Timeout("timeout")

        monkeypatch.setattr(geolocalisation.requests, "get", timeout)
        erreur(
            client.get("/api/geocode", params={"adresse": "Lyon"}),
            503,
            "SERVICE_GEOCODE_INDISPONIBLE",
        )

    def test_geocode_erreur_http_osm(self, client, monkeypatch):
        monkeypatch.setattr(
            geolocalisation.requests,
            "get",
            lambda *a, **kw: self._mock_reponse(
                [], status_error=geolocalisation.requests.exceptions.HTTPError("429 Too Many Requests")
            ),
        )
        erreur(
            client.get("/api/geocode", params={"adresse": "Lyon"}),
            503,
            "SERVICE_GEOCODE_INDISPONIBLE",
        )

    def test_geocode_reponse_inattendue_sans_500(self, client, monkeypatch):
        # Nominatim peut renvoyer {"error": ...} ou des champs None/manquants
        for payload in (
            {"error": "Unable to geocode"},
            [{"lat": "45.75"}],
            [{"lat": "pas_un_float", "lon": "4.85"}],
            ValueError("JSON invalide"),
        ):
            monkeypatch.setattr(
                geolocalisation.requests, "get", lambda *a, p=payload, **kw: self._mock_reponse(p)
            )
            erreur(
                client.get("/api/geocode", params={"adresse": "Lyon"}),
                503,
                "SERVICE_GEOCODE_INDISPONIBLE",
            )

    def test_geocode_importance_null(self, client, monkeypatch):
        monkeypatch.setattr(
            geolocalisation.requests,
            "get",
            lambda *a, **kw: self._mock_reponse(
                [{"lat": "45.764", "lon": "4.835", "display_name": None, "type": None, "importance": None}]
            ),
        )
        reponse = client.get("/api/geocode", params={"adresse": "Lyon"})
        assert reponse.status_code == 200
        assert reponse.json() == {
            "latitude": 45.764,
            "longitude": 4.835,
            "nom_complet": "Lyon",
            "type": "unknown",
            "importance": 0.0,
        }

    def test_geocode_node_renvoie_l_intersection_la_plus_proche(self, client_avec_carte, monkeypatch):
        cible = next(iter(api.planification.carte.nodes.values()))
        monkeypatch.setattr(
            geolocalisation.requests,
            "get",
            lambda *a, **kw: self._mock_reponse(
                [{"lat": str(cible.latitude + 1e-6), "lon": str(cible.longitude - 1e-6)}]
            ),
        )
        reponse = client_avec_carte.get("/api/geocode-node", params={"adresse": "Lyon"})
        assert reponse.status_code == 200
        assert reponse.json() == {
            "id": cible.id, "latitude": cible.latitude, "longitude": cible.longitude}

    def test_geocode_node_sans_carte(self, client, monkeypatch):
        monkeypatch.setattr(
            geolocalisation.requests, "get",
            lambda *a, **kw: self._mock_reponse([{"lat": "45.75", "lon": "4.85"}]),
        )
        erreur(client.get("/api/geocode-node", params={"adresse": "Lyon"}), 409, "CARTE_NON_CHARGEE")

    def test_geocode_node_adresse_non_trouvee(self, client_avec_carte, monkeypatch):
        monkeypatch.setattr(
            geolocalisation.requests, "get", lambda *a, **kw: self._mock_reponse([])
        )
        erreur(
            client_avec_carte.get("/api/geocode-node", params={"adresse": "introuvable"}),
            400,
            "ADRESSE_NON_TROUVEE",
        )
class TestSuppressionLivraison:

    def test_supprime_livraison_non_assignee(
        self, client_avec_livraisons
    ):
        client = client_avec_livraisons

        reponse = client.delete("/api/livraisons/1")

        assert reponse.status_code == 200
        assert reponse.json()["livraisons"] == []
        assert client.get("/api/points-livraisons").json() == []
        assert client.get("/api/points-non-assignes").json() == []


    def test_supprime_livraison_assignee(
        self, client_avec_carte
    ):
        client = client_avec_carte

        assert upload(
            client,
            "/api/upload-livraisons",
            RESSOURCES / "demandePetit2.xml"
        ).status_code == 200

        ajouter_coursier(client)

        assert client.post(
            "/api/coursiers/1/assignLivraisons",
            json=[1, 2]
        ).status_code == 200

        reponse = client.delete("/api/livraisons/1")

        assert reponse.status_code == 200
        assert [
            l["id"] for l in reponse.json()["livraisons"]
        ] == [2]

        coursier = client.get("/api/coursiers/1").json()

        assert [l["id"] for l in coursier["livraisons"]] == [2]
        assert coursier["tournee"] is None

        points = client.get("/api/points-livraisons").json()

        assert {p["livraison"]["id"] for p in points} == {2}

        assert client.post(
            "/api/coursiers/1/assignLivraisons",
            json=[2]
        ).status_code == 200

        assert client.get(
            "/api/exporterPlanification"
        ).status_code == 200


    def test_id_inconnu(self, client_avec_livraisons):
        client = client_avec_livraisons

        erreur(
            client.delete("/api/livraisons/99"),
            404,
            "LIVRAISONS_INCONNUES"
        )

        assert len(
            client.get("/api/demande").json()["livraisons"]
        ) == 1


    def test_sans_demande(self, client_avec_carte):
        erreur(
            client_avec_carte.delete("/api/livraisons/1"),
            409,
            "LIVRAISONS_NON_CHARGEES"
        )


    def test_ajout_apres_suppression(
        self, client_avec_carte
    ):
        client = client_avec_carte

        assert upload(
            client,
            "/api/upload-livraisons",
            RESSOURCES / "demandePetit2.xml"
        ).status_code == 200

        assert client.delete(
            "/api/livraisons/1"
        ).status_code == 200

        reponse = TestAjoutLivraison().ajouter(
            client,
            TestAjoutLivraison.A,
            TestAjoutLivraison.B
        )

        assert reponse.status_code == 200

        assert [
            l["id"] for l in reponse.json()["livraisons"]
        ] == [2, 3]


@pytest.mark.parametrize("route", [api.upload_carte, api.upload_livraisons])
def test_upload_ne_bloque_pas_le_serveur(route):
    # Une route async qui lit un gros XML figerait tout le serveur : ces
    # routes doivent rester en def pour tourner dans un thread à part.
    assert not inspect.iscoroutinefunction(route)
