import { displayLivraisons, lireAssignations } from './displayLivraisons.js';
import { displayTournees, displayPointsNonAssignes } from './displayTournees.js';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './app.css';
import './chargement.css';
import { setupLivreurs } from './displayLivreurs.js';
import { API, ErreurApi, appelerApi, telechargerApi } from './api.js';
import { setupAjoutLivraison } from './ajoutLivraison.js';

// Icônes (traits SVG, prennent la couleur du texte via currentColor).
const svg = (taille, traces, epaisseur = 2) =>
  `<svg width="${taille}" height="${taille}" viewBox="0 0 24 24" fill="none" stroke="currentColor" ` +
  `stroke-width="${epaisseur}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${traces}</svg>`;
const ICONE_LOGO = svg(20, '<circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M8 19h7a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h7"/>');
const ICONE_CHEVRON = svg(16, '<path d="m9 18 6-6-6-6"/>');
const ICONE_CHECK = svg(13, '<path d="M20 6 9 17l-5-5"/>', 3);
const ICONE_CALCUL = svg(16, '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>', 2.2);
const ICONE_COLIS = svg(22, '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5"/><path d="M12 13v8"/>', 1.9);
const ICONE_LIVREURS = svg(22, '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0"/><path d="M16 4a4 4 0 0 1 0 8"/><path d="M22 21a7 7 0 0 0-4-6.3"/>', 1.9);
const ICONE_FERMER = svg(18, '<path d="M15 18 9 12l6-6"/>');
// Import : flèche qui entre dans le bac ; export : flèche qui en sort.
const ICONE_IMPORT = svg(16, '<path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/><path d="m7 11 5 5 5-5"/><path d="M12 4v12"/>');
const ICONE_EXPORT = svg(16, '<path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/><path d="m7 9 5-5 5 5"/><path d="M12 4v12"/>');

document.querySelector('#app').innerHTML = `
  <div class="app">
    <header class="topbar">
      <div class="marque">
        <div class="marque-logo">${ICONE_LOGO}</div>
        <div class="marque-nom">Tournées Lyon</div>
      </div>

      <nav class="etapes" aria-label="Étapes">
        <div class="etape" id="etape-carte">
          <span class="etape-pastille">1</span>
          <div class="etape-texte">
            <span class="etape-libelle">1 · Carte</span>
            <span class="etape-fichier" id="nom-carte">Aucun fichier</span>
          </div>
          <label class="etape-bouton"><span id="libelle-carte">Choisir</span>
            <input type="file" id="fileInputCarte" accept=".xml" />
          </label>
        </div>
        <span class="etape-sep">${ICONE_CHEVRON}</span>
        <div class="etape" id="etape-livraisons">
          <span class="etape-pastille">2</span>
          <div class="etape-texte">
            <span class="etape-libelle">2 · Livraisons</span>
            <span class="etape-fichier" id="nom-livraisons">Aucun fichier</span>
          </div>
          <label class="etape-bouton"><span id="libelle-livraisons">Choisir</span>
            <input type="file" id="fileInputLivraison" accept=".xml" />
          </label>
        </div>
        <span class="etape-sep">${ICONE_CHEVRON}</span>
        <button id="bouton-tournees" class="bouton-calcul" type="button" disabled>
          ${ICONE_CALCUL} 3 · Calculer les tournées
        </button>
      </nav>

      <div class="statut" id="zone-statut" role="status">
        <span class="statut-point"></span>
        <p id="statut">Commencez par uploader une carte.</p>
      </div>

      <div class="actions-fichier" role="group" aria-label="Planification">
        <label class="bouton-secondaire" title="Importer une planification (.xml)">
          ${ICONE_IMPORT}<span>Importer</span>
          <input type="file" id="importer-planification" accept=".xml" />
        </label>
        <button type="button" class="bouton-secondaire" id="sauvegarder-planification" title="Exporter la planification (.xml)">
          ${ICONE_EXPORT}<span>Exporter</span>
        </button>
      </div>
    </header>

    <div class="corps">
      <nav class="rail" aria-label="Panneaux">
        <button type="button" class="rail-onglet" data-onglet="livraisons" aria-pressed="false" aria-controls="tiroir">
          ${ICONE_COLIS}<span class="rail-libelle">Livraisons</span>
          <span class="rail-badge" id="badge-livraisons"></span>
        </button>
        <button type="button" class="rail-onglet" data-onglet="livreurs" aria-pressed="false" aria-controls="tiroir">
          ${ICONE_LIVREURS}<span class="rail-libelle">Livreurs</span>
          <span class="rail-badge" id="badge-livreurs"></span>
        </button>
      </nav>

      <main class="zone-carte">
        <div id="map"></div>
        <div id="zone-tournees" class="zone-tournees"></div>
        <div id="indicateur-chargement" role="status" hidden>
          <span class="spinner" aria-hidden="true">${'<i></i>'.repeat(12)}</span>
          Calcul en cours, veuillez patienter...
        </div>

        <aside id="tiroir" class="tiroir" hidden>
          <div class="tiroir-entete">
            <h2 id="tiroir-titre"></h2>
            <button type="button" class="bouton-icone" id="fermer-tiroir" aria-label="Fermer le panneau">${ICONE_FERMER}</button>
          </div>
          <section class="tiroir-panneau" data-panneau="livraisons">
            <div id="livraisons"><p class="vide">Aucune livraison chargée.</p></div>
            <details class="ajout-livraison">
              <summary>Ajouter une livraison</summary>
              <div id="ajout-livraison"></div>
            </details>
          </section>
          <section class="tiroir-panneau" data-panneau="livreurs" hidden>
            <div id="livreurs" class="tiroir-panneau"></div>
          </section>
        </aside>
      </main>
    </div>
  </div>
`;

const fileInputCarte = document.getElementById('fileInputCarte');
const fileInputLivraison = document.getElementById('fileInputLivraison');
const fileInputPlanification = document.getElementById('importer-planification');
const boutonTournees = document.getElementById('bouton-tournees');
const zoneStatut = document.getElementById('zone-statut');
const statut = document.getElementById('statut');
const zoneTournees = document.getElementById('zone-tournees');
const zoneLivraisons = document.getElementById('livraisons');
const badgeLivraisons = document.getElementById('badge-livraisons');
const badgeLivreurs = document.getElementById('badge-livreurs');
const indicateurChargement = document.getElementById('indicateur-chargement');
const boutonSauvegarderPlanification = document.getElementById('sauvegarder-planification');
let carteChargee = false;

// L'indicateur n'apparaît que si le calcul dure plus de 1s.
const DELAI_INDICATEUR_MS = 1000;

// Demande renvoyée par le dernier upload de livraisons réussi (null sinon) :
// gardée pour réafficher la liste quand les livreurs changent.
let demandeCourante = null;

// Message de la barre du haut. `etat` colore la pastille :
// '' (neutre), 'attente', 'ok' ou 'erreur'.
function afficherStatut(texte, etat = '') {
  statut.textContent = texte;
  statut.title = texte; // texte complet au survol s'il est coupé
  zoneStatut.dataset.etat = etat;
}

function afficherErreur(e, zoneAffichage) {
  const texte = e instanceof ErreurApi ? `Erreur : ${e.message}` : 'Erreur inconnue';
  // Le backend n'a plus la carte ou les livraisons affichées (ex. redémarrage) :
  // on remet l'affichage en accord avec lui.
  if (e?.code === 'CARTE_NON_CHARGEE' || e?.code === 'LIVRAISONS_NON_CHARGEES') synchroniser();
  if (zoneAffichage === statut) {
    afficherStatut(texte, 'erreur');
    return;
  }
  zoneAffichage.textContent = texte;
  zoneAffichage.style.color = '#d32f2f';
}

// Étape de la barre du haut : nom du fichier chargé (ou « Aucun fichier »)
// et coche verte quand l'upload a réussi.
function marquerEtape(id, nomFichier) {
  const etape = document.getElementById(`etape-${id}`);
  const faite = Boolean(nomFichier);
  etape.classList.toggle('faite', faite);
  etape.querySelector('.etape-pastille').innerHTML = faite ? ICONE_CHECK : (id === 'carte' ? '1' : '2');
  etape.querySelector('.etape-fichier').textContent = nomFichier || 'Aucun fichier';
  etape.querySelector('.etape-fichier').title = nomFichier || '';
  document.getElementById(`libelle-${id}`).textContent = faite ? 'Changer' : 'Choisir';
}

// ----- Tiroir latéral : un onglet du rail l'ouvre, un 2e clic le referme -----
const tiroir = document.getElementById('tiroir');
const titreTiroir = document.getElementById('tiroir-titre');
const onglets = document.querySelectorAll('.rail-onglet');
const TITRES = { livraisons: 'Livraisons', livreurs: 'Livreurs' };
let ongletOuvert = null;

function ouvrirOnglet(nom) {
  ongletOuvert = nom;
  tiroir.hidden = nom === null;
  titreTiroir.textContent = TITRES[nom] ?? '';
  onglets.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.onglet === nom)));
  tiroir.querySelectorAll('[data-panneau]').forEach(p => { p.hidden = p.dataset.panneau !== nom; });
}
onglets.forEach(b => b.addEventListener('click', () => {
  const nom = ongletOuvert === b.dataset.onglet ? null : b.dataset.onglet;
  ouvrirOnglet(nom);
  if (nom) synchroniser(); // le panneau montre l'état actuel du backend
}));
document.getElementById('fermer-tiroir').addEventListener('click', () => ouvrirOnglet(null));

// Initialisation de la carte de Lyon. Le zoom passe à droite : à gauche il
// serait caché par le tiroir.
const map = L.map('map', { zoomControl: false }).setView([45.7640, 4.8357], 13);
L.control.zoom({ position: 'topright' }).addTo(map);

// Fond de carte OpenStreetMap
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; OpenStreetMap contributors'
}).addTo(map);

// Couche dédiée aux tournées : on peut la vider/redessiner sans toucher
// au fond de carte.
const tourneeLayer = L.layerGroup().addTo(map);

// Efface la tournée affichée (elle n'est plus valable si un fichier change).
function effacerTournee() {
  tourneeLayer.clearLayers();
  zoneTournees.replaceChildren();
}

// Envoie le fichier choisi dans `input` à l'API (champ "file").
// Renvoie le JSON de la réponse, ou lance une ErreurApi en cas d'erreur.
// (les gestionnaires 'change' ne l'appellent que si un fichier est choisi)
async function uploader(input, url) {
  const formData = new FormData();
  formData.append('file', input.files[0]);
  afficherStatut('Upload en cours...', 'attente');
  return appelerApi(url, { method: 'POST', body: formData });
}

function viderLivraisons() {
  demandeCourante = null;
  zoneLivraisons.innerHTML = '<p class="vide">Aucune livraison chargée.</p>';
  badgeLivraisons.textContent = '';
}

// Remet l'affichage « sans livraisons » (tournée, liste, étape 2, boutons).
function oublierLivraisons() {
  effacerTournee();
  viderLivraisons();
  marquerEtape('livraisons', null);
  fileInputLivraison.value = '';
  boutonTournees.disabled = true;
  boutonSauvegarderPlanification.disabled = true;
  ajout.activer(false);
}

// Remet l'affichage « sans carte » (en plus de « sans livraisons »).
function oublierCarte() {
  oublierLivraisons();
  carteChargee = false;
  marquerEtape('carte', null);
}

// Relit l'état du backend et efface ce qu'il n'a plus : coursiers, carte,
// livraisons. Utile quand le backend a redémarré (il perd tout) sans que la
// page soit rechargée. Appelée à l'ouverture d'un onglet, au retour sur la
// page, sur « Actualiser la liste » et quand une requête signale qu'une
// donnée manque. Si le backend est injoignable, on ne touche à rien.
let synchroEnCours = false;
async function synchroniser() {
  if (synchroEnCours) return; // évite les relectures en rafale
  synchroEnCours = true;
  try {
    await livreurs.recharger(); // liste vidée si le backend n'a plus de carte
    if (!carteChargee) return; // rien d'autre d'affiché à vérifier
    try {
      await appelerApi(`${API}/demande`);
    } catch (e) {
      if (e.code === 'CARTE_NON_CHARGEE') {
        oublierCarte();
        afficherStatut(
          'Le serveur a perdu ses données (redémarrage ?) : rechargez la carte et les livraisons.', 'erreur');
      } else if (e.code === 'LIVRAISONS_NON_CHARGEES' && demandeCourante) {
        oublierLivraisons();
        afficherStatut("Le serveur n'a plus de livraisons : rechargez-les.", 'erreur');
      }
    }
  } finally {
    synchroEnCours = false;
  }
}

// Retour sur l'onglet du navigateur : le backend a pu changer entre-temps.
window.addEventListener('focus', synchroniser);

// Réaffiche la liste des livraisons avec les coursiers donnés
// (rien à faire tant qu'aucune livraison n'est chargée).
function afficherLivraisons(coursiers) {
  badgeLivreurs.textContent = coursiers.length || '';
  if (demandeCourante) displayLivraisons(demandeCourante, coursiers, zoneLivraisons);
}

// 1. Carte : l'upload part dès qu'un fichier est choisi.
// Une nouvelle carte oublie les livraisons précédentes.
fileInputCarte.addEventListener('change', async () => {
  if (fileInputCarte.files.length === 0) return; // l'utilisateur a annulé la sélection du fichier

  const nomFichier = fileInputCarte.files[0].name;
  try {
    const data = await uploader(fileInputCarte, `${API}/upload-carte`);
    carteChargee = true;
    marquerEtape('carte', nomFichier);
    // Nouvelle carte = plus de livraisons ni de coursiers côté backend.
    oublierLivraisons();
    livreurs.recharger();
    afficherStatut(
      `Carte chargée (${data.intersections} intersections). Uploadez maintenant les livraisons.`, 'ok');
  } catch (e) {
    // Carte refusée : le backend garde l'ancienne carte (s'il y en avait une),
    // donc carteChargee et le nom affiché ne changent pas.
    afficherErreur(e, statut);
  }
  fileInputCarte.value = ''; // pour que re-choisir le même fichier relance l'upload
});

// 2. Livraisons : l'upload part dès qu'un fichier est choisi ; affichées dans
// le panneau Livraisons (ouvert automatiquement), avec un choix de coursier
// pour chacune. Le backend a effacé les anciennes assignations.
fileInputLivraison.addEventListener('change', async () => {
  if (fileInputLivraison.files.length === 0) return; // l'utilisateur a annulé la sélection du fichier

  // Vérification côté front pour éviter un appel inutile (le backend
  // répondrait de toute façon CARTE_NON_CHARGEE).
  if (!carteChargee) {
    afficherStatut("Veuillez d'abord uploader la carte.", 'erreur');
    fileInputLivraison.value = ''; // vide le champ pour que l'utilisateur puisse réessayer
    return;
  }

  const nomFichier = fileInputLivraison.files[0].name;
  effacerTournee();
  zoneLivraisons.replaceChildren(); // les anciens choix ne valent plus
  try {
    demandeCourante = await uploader(fileInputLivraison, `${API}/upload-livraisons`);
  } catch (e) {
    afficherErreur(e, statut);
    // En cas d'erreur le backend n'a plus de livraisons chargées.
    viderLivraisons();
    marquerEtape('livraisons', null);
    boutonTournees.disabled = true;
    boutonSauvegarderPlanification.disabled = true;
    ajout.activer(false);
    return;
  } finally {
    fileInputLivraison.value = ''; // pour que re-choisir le même fichier relance l'upload
  }
  marquerEtape('livraisons', nomFichier);
  badgeLivraisons.textContent = demandeCourante.livraisons.length;
  boutonSauvegarderPlanification.disabled = false;
  ajout.activer(true);

  try {
    afficherLivraisons(await appelerApi(`${API}/coursiers`));
  } catch (e) {
    afficherErreur(e, statut);
    return;
  }
  boutonTournees.disabled = false;
  ouvrirOnglet('livraisons');
  afficherStatut(
    'Livraisons chargées. Choisissez un coursier pour chacune, puis calculez les tournées.', 'ok');
});

// 3. Calcul : on envoie les choix des listes déroulantes au backend
// (on vide toutes les assignations, puis on assigne coursier par coursier),
// puis on affiche les tournées qu'il a calculées et, en gris, les livraisons
// sans coursier. Sans aucune assignation, on passe quand même par le vidage
// (le backend peut garder des assignations d'un calcul précédent) : on ne
// voit alors que les points gris.
boutonTournees.addEventListener('click', async () => {
  const assignations = lireAssignations(zoneLivraisons);

  boutonTournees.disabled = true;
  afficherStatut('Calcul des tournées en cours...', 'attente');
  // Affiche l'indicateur seulement si le calcul n'est pas fini au bout de 1s.
  const minuteurIndicateur = setTimeout(() => {
    indicateurChargement.hidden = false;
  }, DELAI_INDICATEUR_MS);
  try {
    // Le vidage doit être terminé avant les assignations (await).
    await appelerApi(`${API}/deleteAllLivraisonsForCoursiers`, { method: 'DELETE' });
    for (const [idCoursier, idsLivraisons] of assignations) {
      await appelerApi(`${API}/coursiers/${idCoursier}/assignLivraisons`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(idsLivraisons)
      });
    }
    displayTournees(await appelerApi(`${API}/tournee`), tourneeLayer, zoneTournees);
    displayPointsNonAssignes(await appelerApi(`${API}/points-non-assignes`), tourneeLayer, zoneTournees);
    afficherStatut(assignations.size === 0
      ? 'Aucune livraison assignée : seules les livraisons non assignées sont affichées.'
      : 'Tournées calculées.', 'ok');
    boutonTournees.disabled = false;
  } catch (e) {
    // Une partie des assignations a pu être faite : on n'affiche rien de faux.
    effacerTournee();
    afficherErreur(e, zoneTournees);
    afficherStatut('Le calcul des tournées a échoué.', 'erreur');
    // Le backend n'a plus de carte ou de livraisons : rien à recalculer tant
    // qu'on ne les a pas (re)chargées.
    const plusDeDonnees = e.code === 'CARTE_NON_CHARGEE' || e.code === 'LIVRAISONS_NON_CHARGEES';
    boutonTournees.disabled = plusDeDonnees;
  } finally {
    // Succès ou erreur : on annule le minuteur (si < 1s, rien ne s'affiche) et on cache l'indicateur.
    clearTimeout(minuteurIndicateur);
    indicateurChargement.hidden = true;
  }
});

// 4. Import : remplace toute la planification (carte, demande, coursiers et
// leurs livraisons). Le backend ne recalcule pas les tournées : on affiche
// les livraisons avec les assignations importées, puis l'utilisateur lance
// le calcul. Si le fichier est refusé, le backend garde la planification
// actuelle : on ne touche donc à rien et on affiche juste l'erreur.
fileInputPlanification.addEventListener('change', async () => {
  if (fileInputPlanification.files.length === 0) return; // l'utilisateur a annulé la sélection du fichier

  const nomFichier = fileInputPlanification.files[0].name;
  let resume;
  try {
    resume = await uploader(fileInputPlanification, `${API}/importerPlanification`);
  } catch (e) {
    afficherErreur(e, statut);
    return;
  } finally {
    fileInputPlanification.value = ''; // pour que re-choisir le même fichier relance l'import
  }

  // La planification a changé côté backend : on repart d'un affichage vide.
  carteChargee = true;
  effacerTournee();
  zoneLivraisons.replaceChildren(); // vide les listes : les choix viendront du fichier importé
  marquerEtape('carte', nomFichier);
  marquerEtape('livraisons', nomFichier);

  try {
    demandeCourante = await appelerApi(`${API}/demande`);
    badgeLivraisons.textContent = demandeCourante.livraisons.length;
    // Relit les livreurs : met à jour le panneau Livreurs et, via onChange,
    // les listes déroulantes (préremplies avec les assignations importées).
    if (!(await livreurs.recharger())) throw new ErreurApi('INCONNUE', 'Impossible de relire les livreurs');
  } catch (e) {
    afficherErreur(e, statut);
    return;
  }

  boutonTournees.disabled = false;
  boutonSauvegarderPlanification.disabled = false;
  ajout.activer(true);
  ouvrirOnglet('livraisons');
  afficherStatut(
    `Planification importée (${resume.livraisons} livraison(s), ${resume.coursiers} livreur(s)). ` +
    'Calculez les tournées pour les afficher.', 'ok');
});

// 5. Export : le backend renvoie la planification en XML ; on la propose au
// téléchargement sous le nom planification.xml (lien <a download> temporaire).
boutonSauvegarderPlanification.disabled = true; // actif dès que des livraisons sont chargées
boutonSauvegarderPlanification.addEventListener('click', async () => {
  boutonSauvegarderPlanification.disabled = true;
  try {
    const fichier = await telechargerApi(`${API}/exporterPlanification`);
    const url = URL.createObjectURL(fichier);
    const lien = document.createElement('a');
    lien.href = url;
    lien.download = 'planification.xml';
    lien.click();
    URL.revokeObjectURL(url);
    afficherStatut('Planification exportée (planification.xml).', 'ok');
  } catch (e) {
    afficherErreur(e, statut);
  } finally {
    boutonSauvegarderPlanification.disabled = false;
  }
});

// Quand les livreurs changent, les listes déroulantes sont mises à jour
// (les choix en cours sont gardés).
const livreurs = setupLivreurs(document.getElementById('livreurs'), {
  onChange: afficherLivraisons,
  onActualiser: synchroniser,
});

// Ajout manuel d'une livraison : le backend renvoie la demande complétée.
// La nouvelle livraison n'est assignée à personne ; les choix en cours dans
// les listes déroulantes sont gardés.
const ajout = setupAjoutLivraison(
  document.getElementById('ajout-livraison'),
  async demande => {
    demandeCourante = demande;
    badgeLivraisons.textContent = demande.livraisons.length;

    afficherLivraisons(
      await appelerApi(`${API}/coursiers`)
    );

    boutonTournees.disabled = false;
    boutonSauvegarderPlanification.disabled = false;

    // Les tournées affichées ne contiennent pas la nouvelle livraison.
    afficherStatut(
      'Livraison ajoutée. Choisissez un coursier, puis calculez les tournées.', 'ok');
  }
);

// Au chargement de la page : le backend garde sa planification en mémoire
// (carte, demande, coursiers et tournées) même quand on actualise la page.
// On la relit pour réafficher ce qu'il a déjà, au lieu de repartir de zéro.
// Le backend ne garde pas les noms des fichiers : les étapes affichent
// « Carte chargée » / « Livraisons chargées ».
async function restaurerDepuisBackend() {
  let demande;
  try {
    demande = await appelerApi(`${API}/demande`);
  } catch (e) {
    // Carte chargée mais pas de livraisons : on reprend à l'étape 2.
    if (e.code === 'LIVRAISONS_NON_CHARGEES') {
      carteChargee = true;
      marquerEtape('carte', 'Carte chargée');
      afficherStatut('Carte déjà chargée sur le serveur. Uploadez maintenant les livraisons.', 'ok');
    }
    // Pas de carte (ou backend injoignable) : la page reste dans son état initial.
    return;
  }

  carteChargee = true;
  demandeCourante = demande;
  marquerEtape('carte', 'Carte chargée');
  marquerEtape('livraisons', 'Livraisons chargées');
  badgeLivraisons.textContent = demande.livraisons.length;
  // Relit les coursiers : les listes déroulantes reprennent les assignations
  // du backend (celles du dernier calcul).
  await livreurs.recharger();
  boutonTournees.disabled = false;
  boutonSauvegarderPlanification.disabled = false;
  ajout.activer(true);

  // Tournées déjà calculées : on les redessine (avec les points non assignés),
  // comme après un clic sur « Calculer ».
  try {
    const coursiers = await appelerApi(`${API}/tournee`);
    if (coursiers.some(c => c.tournee?.chemin?.length > 0)) {
      displayTournees(coursiers, tourneeLayer, zoneTournees);
      displayPointsNonAssignes(await appelerApi(`${API}/points-non-assignes`), tourneeLayer, zoneTournees);
      afficherStatut('Planification du serveur rechargée, avec ses tournées.', 'ok');
      return;
    }
  } catch {
    // Tournées illisibles : on garde au moins les livraisons affichées.
  }
  afficherStatut(
    'Livraisons du serveur rechargées. Choisissez un coursier pour chacune, puis calculez les tournées.', 'ok');
}

restaurerDepuisBackend();
