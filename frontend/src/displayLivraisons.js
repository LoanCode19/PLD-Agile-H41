import { GRIS, couleurCoursier } from './couleurs.js';
import { creerBoutonSupprimer } from './boutonSupprimer.js';

/**
 * Heure lisible ; au-delà de 24h, indique le jour (J+n).
 * @param {number} seconds secondes après minuit
 * @returns {string} ex : '08:05' ou '01:30 (J+1)'
 */
export function formatTime(seconds) {
  const jours = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);

  const heure = `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}`;
  return jours > 0 ? `${heure} (J+${jours})` : heure;
}

/**
 * Durée lisible.
 * @param {number} seconds
 * @returns {string} ex : '5 min' ou '5 min 30 s'
 */
function formatDuration(seconds) {
  if (seconds === 0) {
    return '0 min';
  }

  const minutes = Math.floor(seconds / 60);
  const remainingSeconds = seconds % 60;

  if (remainingSeconds === 0) {
    return `${minutes} min`;
  }

  return `${minutes} min ${remainingSeconds} s`;
}

/**
 * Nom affiché d'un coursier dans les listes déroulantes.
 * @param {{id: number, prenom: string, nom: string}} coursier
 * @returns {string} « Prénom Nom », ou « Coursier <id> » s'il n'a pas de nom
 */
function nomCoursier(coursier) {
  const nom = `${coursier.prenom} ${coursier.nom}`.trim();
  return nom || `Coursier ${coursier.id}`;
}

/**
 * Choix faits dans les listes déroulantes de `zone`.
 * @param {HTMLElement} zone
 * @returns {Map<number, number>} idLivraison -> idCoursier (les livraisons
 *   « Non assignée » n'y sont pas)
 */
function choixActuels(zone) {
  const choix = new Map();
  zone.querySelectorAll('select[data-livraison]').forEach(select => {
    if (select.value) choix.set(Number(select.dataset.livraison), Number(select.value));
  });
  return choix;
}

/**
 * Assignations à envoyer au backend, lues dans les listes déroulantes de `zone`.
 * @param {HTMLElement} zone
 * @returns {Map<number, number[]>} idCoursier -> [ids des livraisons]
 */
export function lireAssignations(zone) {
  const parCoursier = new Map();
  for (const [idLivraison, idCoursier] of choixActuels(zone)) {
    if (!parCoursier.has(idCoursier)) parCoursier.set(idCoursier, []);
    parCoursier.get(idCoursier).push(idLivraison);
  }
  return parCoursier;
}

// Petites flèches devant les adresses : vers le haut = enlèvement, vers le bas = livraison
// (mêmes symboles que sur la carte).
const FLECHE_HAUT =
  '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" ' +
  'stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Enlèvement"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>';
const FLECHE_BAS =
  '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.8" ' +
  'stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Livraison"><path d="M12 5v14"/><path d="m19 12-7 7-7-7"/></svg>';

// Filtre choisi (« toutes » ou « non-assignees ») : gardé d'un affichage à l'autre.
let filtre = 'toutes';

/**
 * Une ligne « flèche + adresse + durée ». textContent pour les valeurs venant
 * du backend (pas d'injection HTML).
 * @param {string} fleche SVG de la flèche (FLECHE_HAUT ou FLECHE_BAS)
 * @param {number} adresse id de l'intersection
 * @param {number} duree temps sur place, en secondes
 * @returns {HTMLSpanElement}
 */
function lignePoint(fleche, adresse, duree) {
  const ligne = document.createElement('span');
  ligne.className = 'liv-point';
  ligne.innerHTML = fleche;
  const b = document.createElement('b');
  b.textContent = `#${adresse}`;
  const d = document.createElement('span');
  d.textContent = formatDuration(duree);
  ligne.append(b, d);
  return ligne;
}

/**
 * Affiche la demande, avec pour chaque livraison une liste déroulante pour
 * choisir son coursier.
 * Si les listes sont déjà affichées (ex. on vient d'ajouter un livreur), les
 * choix en cours sont conservés ; sinon on présélectionne le coursier auquel
 * le backend a déjà assigné la livraison.
 * @param {object} data la demande (GET /api/demande)
 * @param {object[]} coursiers les coursiers (GET /api/coursiers)
 * @param {HTMLElement} zone élément où dessiner la liste
 * @param {(id: number) => void} onDelete appelée avec l'id de la livraison à supprimer
 */
export function displayLivraisons(data, coursiers, zone, onDelete) {
  // Les erreurs sont traitées avant (appelerApi) : `data` est toujours valide.
  const choixEnCours = choixActuels(zone);

  // Conserver également les choix « Non assignée ».
  zone.querySelectorAll('select[data-livraison]').forEach(select => {
    if (select.value === '') {
      choixEnCours.set(Number(select.dataset.livraison), null);
    }
  });

  zone.replaceChildren();

  // idLivraison -> idCoursier, d'après le backend.
  const assigneeA = new Map();
  for (const coursier of coursiers) {
    for (const livraison of coursier.livraisons) assigneeA.set(livraison.id, coursier.id);
  }

  // En-tête : résumé de la demande + filtre.
  const entete = document.createElement('div');
  entete.className = 'liv-entete';

  const resume = document.createElement('div');
  resume.className = 'liv-resume';
  for (const [libelle, valeur] of [
    ['Entrepôt', `#${data.adresse_entrepot}`],
    ['Départ', formatTime(data.heure_depart)],
    ['Livraisons', String(data.livraisons.length)],
  ]) {
    const carte = document.createElement('div');
    const small = document.createElement('small');
    small.textContent = libelle;
    const strong = document.createElement('strong');
    strong.textContent = valeur;
    strong.title = valeur;
    carte.append(small, strong);
    resume.appendChild(carte);
  }
  entete.appendChild(resume);

  if (coursiers.length === 0) {
    const aide = document.createElement('p');
    aide.className = 'liv-alerte';
    aide.textContent = 'Aucun livreur : ajoutez des livreurs pour pouvoir assigner les livraisons.';
    entete.appendChild(aide);
  }

  const filtres = document.createElement('div');
  filtres.className = 'filtres';
  filtres.setAttribute('role', 'group');
  filtres.setAttribute('aria-label', 'Filtrer les livraisons');
  const boutonToutes = document.createElement('button');
  const boutonNonAssignees = document.createElement('button');
  for (const [bouton, valeur] of [[boutonToutes, 'toutes'], [boutonNonAssignees, 'non-assignees']]) {
    bouton.type = 'button';
    bouton.className = 'filtre';
    bouton.addEventListener('click', () => {
      filtre = valeur;
      appliquerFiltre();
    });
  }
  filtres.append(boutonToutes, boutonNonAssignees);
  entete.appendChild(filtres);

  const list = document.createElement('ul');
  list.className = 'liv-liste defile';

  data.livraisons.forEach(livraison => {
    const item = document.createElement('li');
    item.className = 'liv-ligne';

    // On affiche l'id donné par l'API (et non la position dans la liste) :
    // c'est le même numéro que celui affiché sur la carte.
    const numero = document.createElement('span');
    numero.className = 'liv-numero';
    numero.textContent = livraison.id;

    const points = document.createElement('div');
    points.className = 'liv-points';
    points.append(
      lignePoint(FLECHE_HAUT, livraison.adresse_enlevement, livraison.duree_enlevement),
      lignePoint(FLECHE_BAS, livraison.adresse_livraison, livraison.duree_livraison),
    );

    const select = document.createElement('select');
    select.dataset.livraison = livraison.id;
    select.setAttribute('aria-label', `Livreur de la livraison ${livraison.id}`);
    select.add(new Option('Non assignée', ''));
    for (const coursier of coursiers) {
      select.add(new Option(nomCoursier(coursier), coursier.id));
    }
    const choisi = choixEnCours.has(livraison.id)
      ? choixEnCours.get(livraison.id)
      : assigneeA.get(livraison.id);
    // Un coursier qui n'existe plus (ex. nouvelle carte) retombe sur « Non assignée ».
    select.value = coursiers.some(c => c.id === choisi) ? String(choisi) : '';
    select.addEventListener('change', appliquerFiltre);

    const supprimer = creerBoutonSupprimer(
      `Supprimer la livraison ${livraison.id}`, () => onDelete(livraison.id));

    item.append(numero, points, select, supprimer);
    list.appendChild(item);
  });

  zone.append(entete, list);
  appliquerFiltre();

  /**
   * Met à jour les compteurs du filtre et masque les lignes déjà assignées
   * quand on ne veut voir que les non assignées.
   */
  function appliquerFiltre() {
    const lignes = [...list.querySelectorAll('.liv-ligne')];
    let nbNonAssignees = 0;
    for (const ligne of lignes) {
      const idCoursier = ligne.querySelector('select').value;
      const nonAssignee = idCoursier === '';
      if (nonAssignee) nbNonAssignees++;
      ligne.classList.toggle('non-assignee', nonAssignee);
      // Pastille du numéro : couleur du coursier choisi (la même que sur la
      // carte), gris si la livraison n'est assignée à personne.
      ligne.querySelector('.liv-numero').style.background =
        nonAssignee ? GRIS : couleurCoursier(Number(idCoursier));
      ligne.hidden = filtre === 'non-assignees' && !nonAssignee;
    }
    boutonToutes.textContent = `Toutes (${lignes.length})`;
    boutonNonAssignees.textContent = `Non assignées (${nbNonAssignees})`;
    boutonToutes.setAttribute('aria-pressed', String(filtre === 'toutes'));
    boutonNonAssignees.setAttribute('aria-pressed', String(filtre === 'non-assignees'));
  }
}
