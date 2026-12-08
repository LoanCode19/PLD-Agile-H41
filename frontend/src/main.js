import { displayLivraisons, lireAssignations } from './displayLivraisons.js';
import { displayTournees, displayPointsNonAssignes } from './displayTournees.js';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import './app.css';
import './chargement.css';
import { setupLivreurs } from './displayLivreurs.js';
import { API, ErreurApi, appelerApi, telechargerApi } from './api.js';
import { setupAjoutLivraison } from './ajoutLivraison.js';

/**
 * Icône SVG en traits (prend la couleur du texte via currentColor).
 * @param {number} taille largeur et hauteur en px
 * @param {string} traces éléments SVG (<path>...) dans un repère 24×24
 * @param {number} [epaisseur] épaisseur du trait
 * @returns {string} le code SVG
 */
const svg = (taille, traces, epaisseur = 2) =>
  `<svg width="${taille}" height="${taille}" viewBox="0 0 24 24" fill="none" stroke="currentColor" ` +
  `stroke-width="${epaisseur}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${traces}</svg>`;
const ICONE_CHECK = svg(13, '<path d="M20 6 9 17l-5-5"/>', 3);

const fileInputCarte = document.getElementById('fileInputCarte');
const fileInputLivraison = document.getElementById('fileInputLivraison');
const fileInputPlanification = document.getElementById('importer-planification');
const boutonTournees = document.getElementById('bouton-tournees');
const boutonAssignerAuto = document.getElementById('bouton-assigner-auto');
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
let coursiersCourants = []; // coursiers affichés, envoyés à l'assignation automatique

/**
 * Affiche un message dans la barre du haut.
 * @param {string} texte
 * @param {string} [etat] couleur de la pastille : '' (neutre), 'attente', 'ok' ou 'erreur'
 */
function afficherStatut(texte, etat = '') {
  statut.textContent = texte;
  statut.title = texte; // texte complet au survol s'il est coupé
  zoneStatut.dataset.etat = etat;
}

/**
 * Affiche une erreur, et resynchronise si le backend a perdu ses données.
 * @param {Error} e l'erreur attrapée (message affiché si c'est une ErreurApi)
 * @param {HTMLElement} zoneAffichage `statut` (barre du haut) ou autre zone, écrite en rouge
 */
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

/**
 * Met à jour une étape de la barre du haut : nom du fichier chargé (ou
 * « Aucun fichier ») et coche verte quand l'upload a réussi.
 * @param {'carte'|'livraisons'} id
 * @param {string|null} nomFichier null = étape pas encore faite
 */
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

/**
 * Ouvre le tiroir sur un panneau, ou le ferme.
 * @param {'livraisons'|'livreurs'|null} nom null = fermer le tiroir
 */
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

/** Efface la tournée affichée (elle n'est plus valable si un fichier change). */
function effacerTournee() {
  tourneeLayer.clearLayers();
  zoneTournees.replaceChildren();
  zoneTournees.style.color = ''; // afficherErreur l'a peut-être mise en rouge
}

// Pendant un calcul, on bloque ce qui changerait les données en cours d'envoi
// (nouveau fichier, suppression) : sinon les assignations envoyées porteraient
// sur une demande ou des coursiers qui n'existent plus.
const champsFichier = [fileInputCarte, fileInputLivraison, fileInputPlanification];
/** @param {boolean} verrou true pendant un calcul, false à la fin */
function verrouillerPendantCalcul(verrou) {
  champsFichier.forEach(champ => { champ.disabled = verrou; });
  // Classe sur <body> plutôt que disabled : les listes peuvent être
  // redessinées pendant le calcul (resynchronisation), avec de nouveaux boutons.
  document.body.classList.toggle('calcul-en-cours', verrou);
}

/**
 * Envoie le fichier choisi dans `input` à l'API (champ "file").
 * Les gestionnaires 'change' ne l'appellent que si un fichier est choisi.
 * @param {HTMLInputElement} input champ fichier
 * @param {string} url route d'upload
 * @returns {Promise<any>} le JSON de la réponse
 * @throws {ErreurApi}
 */
async function uploader(input, url) {
  const formData = new FormData();
  formData.append('file', input.files[0]);
  afficherStatut('Upload en cours...', 'attente');
  return appelerApi(url, { method: 'POST', body: formData });
}

// Bouton « Assigner automatiquement » : inactif s'il n'y a rien à répartir,
// avec la raison affichée en dessous.
const aideAssignerAuto = document.getElementById('aide-assigner-auto');

/** Active ou non le bouton « Assigner automatiquement » et affiche pourquoi. */
function majBoutonAssigner() {
  const libres = [...zoneLivraisons.querySelectorAll('select[data-livraison]')]
    .filter(s => s.value === '');
  let raison = '';
  if (!demandeCourante) raison = 'Chargez des livraisons pour les répartir.';
  else if (coursiersCourants.length === 0) raison = 'Ajoutez au moins un livreur.';
  else if (libres.length === 0) raison = 'Toutes les livraisons ont un livreur.';
  boutonAssignerAuto.disabled = raison !== '';
  aideAssignerAuto.textContent = raison;
}

// Un choix dans une liste déroulante peut libérer ou assigner une livraison.
zoneLivraisons.addEventListener('change', majBoutonAssigner);

/** Oublie la demande et vide le panneau Livraisons. */
function viderLivraisons() {
  demandeCourante = null;
  zoneLivraisons.innerHTML = '<p class="vide">Aucune livraison chargée.</p>';
  badgeLivraisons.textContent = '';
  majBoutonAssigner();
}

/** Remet l'affichage « sans livraisons » (tournée, liste, étape 2, boutons). */
function oublierLivraisons() {
  effacerTournee();
  viderLivraisons();
  marquerEtape('livraisons', null);
  fileInputLivraison.value = '';
  boutonTournees.disabled = true;
  boutonSauvegarderPlanification.disabled = true;
  ajout.activer(false);
}

/** Remet l'affichage « sans carte » (en plus de « sans livraisons »). */
function oublierCarte() {
  oublierLivraisons();
  carteChargee = false;
  marquerEtape('carte', null);
}

let synchroEnCours = false;
/**
 * Relit l'état du backend et efface ce qu'il n'a plus : coursiers, carte,
 * livraisons. Utile quand le backend a redémarré (il perd tout) sans que la
 * page soit rechargée. Appelée à l'ouverture d'un onglet, au retour sur la
 * page et quand une requête signale qu'une donnée manque. Si le backend est
 * injoignable, on ne touche à rien.
 * @returns {Promise<void>}
 */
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

/**
 * Réaffiche la liste des livraisons avec les coursiers donnés
 * (rien à faire tant qu'aucune livraison n'est chargée).
 * @param {object[]} coursiers les coursiers du backend
 */
function afficherLivraisons(coursiers) {
  coursiersCourants = coursiers;
  badgeLivreurs.textContent = coursiers.length || '';

  if (demandeCourante) {
    displayLivraisons(
      demandeCourante,
      coursiers,
      zoneLivraisons,
      supprimerLivraison
    );
  }
  majBoutonAssigner();
}

/**
 * Redessine les tournées valides et, en gris, les points sans tournée.
 * @param {object[]} coursiers les coursiers avec leur tournée (GET /api/tournee)
 * @returns {Promise<void>}
 */
async function redessinerTournees(coursiers) {
  const points = await appelerApi(`${API}/points-livraisons`);

  // Trois cas pour une livraison : dans une tournée calculée (déjà dessinée
  // par displayTournees), assignée mais sans tournée, ou assignée à personne.
  const avecTournee = new Set(
    coursiers
      .filter(c => c.tournee?.chemin?.length > 0)
      .flatMap(c => c.livraisons.map(l => l.id))
  );

  const assignes = new Set(
    coursiers.flatMap(c => c.livraisons.map(l => l.id))
  );

  const restants = points.filter(
    p => !avecTournee.has(p.livraison.id)
  );

  displayTournees(coursiers, tourneeLayer, zoneTournees);

  displayPointsNonAssignes(
    restants.filter(p => !assignes.has(p.livraison.id)),
    tourneeLayer,
    zoneTournees
  );

  displayPointsNonAssignes(
    restants.filter(p => assignes.has(p.livraison.id)),
    tourneeLayer,
    zoneTournees,
    true
  );
}


let suppressionEnCours = false;

/**
 * Supprime une livraison (après confirmation) puis actualise la liste et la carte.
 * Ignoré pendant un calcul ou une autre suppression.
 * @param {number} id id de la livraison
 * @returns {Promise<void>}
 */
async function supprimerLivraison(id) {
  if (suppressionEnCours || boutonTournees.disabled) return;

  if (!window.confirm(`Supprimer la livraison ${id} ?`)) {
    return;
  }

  suppressionEnCours = true;
  boutonTournees.disabled = true;
  boutonSauvegarderPlanification.disabled = true;

  let supprimee = false;

  try {
    demandeCourante = await appelerApi(
      `${API}/livraisons/${id}`,
      { method: 'DELETE' }
    );

    supprimee = true;

    badgeLivraisons.textContent =
      demandeCourante.livraisons.length;

    effacerTournee();

    const coursiers = await appelerApi(`${API}/tournee`);

    afficherLivraisons(coursiers);

    await redessinerTournees(coursiers);

    afficherStatut(
      'Livraison supprimée. Recalculez les tournées si nécessaire.',
      'ok'
    );

  } catch (e) {
    if (supprimee) {
      afficherStatut(
        `Livraison supprimée, mais actualisation impossible : ${e.message}`,
        'erreur'
      );
    } else {
      afficherErreur(e, statut);
    }

  } finally {
    suppressionEnCours = false;
    boutonTournees.disabled = !demandeCourante;
    boutonSauvegarderPlanification.disabled = !demandeCourante;
  }
}

/**
 * Supprime un coursier (après confirmation) ; ses livraisons redeviennent
 * non assignées. Actualise ensuite les listes et la carte.
 * Ignoré pendant un calcul ou une autre suppression.
 * @param {number} id id du coursier
 * @returns {Promise<void>}
 */
async function supprimerCoursier(id) {
  if (
    suppressionEnCours ||
    (demandeCourante && boutonTournees.disabled)
  ) return;

  if (!window.confirm(`Supprimer le coursier ${id} ?`)) {
    return;
  }

  suppressionEnCours = true;
  boutonAssignerAuto.disabled = true;
  boutonTournees.disabled = true;
  boutonSauvegarderPlanification.disabled = true;

  let supprime = false;

  try {
    await appelerApi(`${API}/coursiers/${id}`, {
      method: 'DELETE'
    });

    supprime = true;

    if (demandeCourante) {
      effacerTournee();
    }

    if (!(await livreurs.recharger())) {
      throw new Error('Impossible de relire les coursiers.');
    }

    if (demandeCourante) {
      await redessinerTournees(coursiersCourants);
    }

    afficherStatut(
      'Coursier supprimé. Ses livraisons ne sont plus assignées.',
      'ok'
    );

  } catch (e) {
    if (supprime) {
      afficherStatut(
        `Coursier supprimé, mais actualisation impossible : ${e.message}`,
        'erreur'
      );
    } else {
      afficherErreur(e, statut);
    }

  } finally {
    suppressionEnCours = false;
    boutonTournees.disabled = !demandeCourante;
    boutonSauvegarderPlanification.disabled = !demandeCourante;
    majBoutonAssigner();
  }
}

/**
 * Assigne les livraisons : celles choisies à la main dans le front sont gardées,
 * les autres sont réparties entre les coursiers affichés pour que le dernier
 * rentre le plus tôt possible. Le backend renvoie les coursiers avec leurs
 * livraisons ; les tournées ne sont pas calculées (bouton « Calculer les tournées »).
 * @returns {Promise<void>}
 */
async function assignerAutomatiquement() {
  boutonAssignerAuto.disabled = true;
  try {
    const corps = {
      coursiers: coursiersCourants.map(({ id, nom, prenom }) => ({ id, nom, prenom })),
      assignees: Object.fromEntries(lireAssignations(zoneLivraisons))
    };
    const coursiers = await appelerApi(`${API}/automatic_assign`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corps)
    });
    effacerTournee();
    // Vider la liste : sinon les anciens choix (dont « Non assignée ») seraient conservés
    // et masqueraient les nouvelles assignations du backend.
    zoneLivraisons.replaceChildren();
    afficherLivraisons(coursiers);
    // Garde sur la carte les tournées encore valides et les points sans tournée.
    await redessinerTournees(coursiers);
    afficherStatut('Livraisons assignées automatiquement. Calculez les tournées.', 'ok');
  } catch (e) {
    afficherErreur(e, statut);
  } finally {
    majBoutonAssigner();
  }
}

boutonAssignerAuto.addEventListener('click', () => assignerAutomatiquement());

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
  // Premier calcul automatique : affiche les livraisons sur la carte.
  await calculerTournees({ auto: true });
});

/**
 * Envoie au backend les assignations choisies dans les listes déroulantes :
 * on vide d'abord les livraisons de tous les coursiers, puis on assigne à
 * chacun les siennes.
 * @param {object} [options]
 * @param {boolean} [options.calculer] true : le backend calcule aussi chaque
 *   tournée ; false : il enregistre seulement les livraisons (ex. pour l'export)
 * @returns {Promise<Map<number, number[]>>} les assignations envoyées
 *   (idCoursier -> [ids des livraisons])
 */
async function envoyerAssignations({ calculer = true } = {}) {
  const assignations = lireAssignations(zoneLivraisons);
  const route = calculer ? 'assignLivraisons' : 'assignLivraisonsSansTournee';
  if (calculer) {
    await appelerApi(`${API}/deleteAllLivraisonsForCoursiers`, { method: 'DELETE' });
  } else {
    // Sans calcul (export) : pas de remise à zéro globale, qui effacerait les
    // tournées. On envoie une liste à chaque coursier (vide s'il n'a rien) ;
    // le backend garde la tournée de ceux dont les livraisons n'ont pas changé.
    for (const { id } of coursiersCourants) {
      if (!assignations.has(id)) assignations.set(id, []);
    }
  }
  // Toutes les requêtes partent en même temps : chaque tournée est limitée
  // à ~10 s côté backend, donc l'attente totale reste d'environ 10 s quel
  // que soit le nombre de coursiers (au lieu de 10 s par coursier).
  await Promise.all([...assignations].map(([idCoursier, idsLivraisons]) =>
    appelerApi(`${API}/coursiers/${idCoursier}/${route}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(idsLivraisons)
    })
  ));
  return assignations;
}

/**
 * 3. Calcul : envoie les assignations, calcule les tournées et les dessine.
 * @param {object} [options]
 * @param {boolean} [options.auto] true quand il est lancé automatiquement
 *   après le chargement des livraisons (pour afficher les points sur la
 *   carte) ; change seulement le message affiché
 * @returns {Promise<void>}
 */
async function calculerTournees({ auto = false } = {}) {
  boutonTournees.disabled = true;
  verrouillerPendantCalcul(true);
  afficherStatut('Calcul des tournées en cours...', 'attente');
  const minuteurIndicateur = setTimeout(() => {
    indicateurChargement.hidden = false;
  }, DELAI_INDICATEUR_MS);
  try {
    const assignations = await envoyerAssignations();
    displayTournees(await appelerApi(`${API}/tournee`), tourneeLayer, zoneTournees);
    displayPointsNonAssignes(await appelerApi(`${API}/points-non-assignes`), tourneeLayer, zoneTournees);

    if (auto) {
      afficherStatut(
        'Livraisons chargées (points en gris sur la carte). ' +
        'Choisissez un coursier pour chacune, puis calculez les tournées.', 'ok');
    } else {
      afficherStatut(assignations.size === 0
        ? 'Aucune livraison assignée : seules les livraisons non assignées sont affichées.'
        : 'Tournées calculées.', 'ok');
    }
    boutonTournees.disabled = false;
  } catch (e) {
    effacerTournee();
    afficherErreur(e, zoneTournees);
    afficherStatut('Le calcul des tournées a échoué.', 'erreur');
    const plusDeDonnees = e.code === 'CARTE_NON_CHARGEE' || e.code === 'LIVRAISONS_NON_CHARGEES';
    boutonTournees.disabled = plusDeDonnees;
  } finally {
    clearTimeout(minuteurIndicateur);
    indicateurChargement.hidden = true;
    verrouillerPendantCalcul(false);
  }
}

boutonTournees.addEventListener('click', () => calculerTournees());

// 4. Import : remplace toute la planification (carte, demande, coursiers et
// leurs livraisons). Le backend ne recalcule pas les tournées : comme après
// un chargement de livraisons, tous les points sont affichés en gris sur la
// carte (non assignés), les listes déroulantes reprennent les assignations
// importées, puis l'utilisateur lance le calcul. Si le fichier est refusé,
// le backend garde la planification actuelle : on ne touche donc à rien et
// on affiche juste l'erreur.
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
    // Pas de tournée calculée : tous les points en gris, assignés ou non.
    displayTournees([], tourneeLayer, zoneTournees);
    displayPointsNonAssignes(await appelerApi(`${API}/points-livraisons`), tourneeLayer, zoneTournees);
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

// 5. Export : on envoie d'abord au backend les assignations affichées, sans
// calculer les tournées (l'export ne les contient pas), puis le backend
// renvoie la planification en XML ; on la propose au téléchargement sous le
// nom planification.xml (lien <a download> temporaire).
boutonSauvegarderPlanification.disabled = true; // actif dès que des livraisons sont chargées
boutonSauvegarderPlanification.addEventListener('click', async () => {
  boutonSauvegarderPlanification.disabled = true;
  try {
    await envoyerAssignations({ calculer: false });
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
  onDelete: supprimerCoursier,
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

    // Redessine la carte avec la nouvelle livraison (en gris, non assignée).
    // displayTournees vide la couche : les tournées déjà calculées sont
    // redessinées telles quelles. Sans tournée calculée (ex. juste après un
    // import), on garde l'affichage « tous les points en gris ».
    const coursiers = await appelerApi(`${API}/tournee`);
    await redessinerTournees(coursiers);

    // Les tournées affichées ne contiennent pas la nouvelle livraison.
    afficherStatut(
      'Livraison ajoutée. Choisissez un coursier, puis calculez les tournées.', 'ok');
  }
);

/**
 * Au chargement de la page : le backend garde sa planification en mémoire
 * (carte, demande, coursiers et tournées) même quand on actualise la page.
 * On la relit pour réafficher ce qu'il a déjà, au lieu de repartir de zéro.
 * Le backend ne garde pas les noms des fichiers : les étapes affichent
 * « Carte chargée » / « Livraisons chargées ».
 * @returns {Promise<void>}
 */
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

  // On redessine toujours la carte : les tournées déjà calculées (s'il y en a)
  // et, en gris, les livraisons non assignées.
  try {
    const coursiers = await appelerApi(`${API}/tournee`);
    const aDesTournees = coursiers.some(c => c.tournee?.chemin?.length > 0);
    await redessinerTournees(coursiers);
    afficherStatut(aDesTournees
      ? 'Planification du serveur rechargée, avec ses tournées.'
      : 'Livraisons du serveur rechargées (points en gris sur la carte). ' +
        'Choisissez un coursier pour chacune, puis calculez les tournées.', 'ok');
    return;
  } catch {
    // Affichage carte impossible : on garde au moins les livraisons dans le panneau.
  }
  afficherStatut(
    'Livraisons du serveur rechargées. Choisissez un coursier pour chacune, puis calculez les tournées.', 'ok');
}

restaurerDepuisBackend();
