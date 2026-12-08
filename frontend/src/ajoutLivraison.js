import { API, appelerApi } from './api.js';

// Chaque adresse se saisit en texte : le backend la géocode et renvoie
// l'intersection la plus proche, dont l'id est envoyé à addNewDelivery.
const ICONE_LOUPE =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" ' +
  'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>';
/**
 * HTML d'un champ d'adresse avec son bouton loupe.
 * @param {string} cible 'adresse_enlevement' ou 'adresse_livraison'
 * @param {string} libelle fin du libellé (ex : "d'enlèvement")
 * @returns {string}
 */
const champAdresse = (cible, libelle) => `
  <div class="champ">
    <label for="recherche-${cible}">Adresse ${libelle}</label>
    <div class="recherche">
      <input type="text" id="recherche-${cible}" data-cible="${cible}"
             placeholder="Ex. Gare Part-Dieu, Lyon" autocomplete="off" />
      <button type="button" class="bouton-secondaire" data-cible="${cible}"
              title="Rechercher" aria-label="Rechercher l'adresse ${libelle}">${ICONE_LOUPE}</button>
    </div>
    <span class="adresse-trouvee" data-cible="${cible}" hidden></span>
  </div>`;

/**
 * Formulaire « Ajouter une livraison », affiché dans le panneau Livraisons
 * sous un <details>.
 * @param {HTMLElement} zone élément où dessiner le formulaire
 * @param {(demande: object) => (void|Promise<void>)} [onAjout] appelée avec la
 *   demande renvoyée par le backend après un ajout réussi (pour actualiser l'affichage)
 * @returns {{activer: (actif: boolean) => void}}
 */
export function setupAjoutLivraison(zone, onAjout = () => {}) {
  zone.innerHTML = `
    <form id="form-ajout-livraison" class="ajout-formulaire">
      ${champAdresse('adresse_enlevement', "d'enlèvement")}
      ${champAdresse('adresse_livraison', 'de livraison')}
      <div class="form-grille">
        <fieldset class="champ champ-duree">
          <legend>Durée d'enlèvement</legend>
          <div class="duree">
            <input type="number" name="minutes_enlevement" min="0" step="1" value="0" required
                   aria-label="Durée d'enlèvement, minutes" /><span>min</span>
            <input type="number" name="secondes_enlevement" min="0" max="59" step="1" value="0" required
                   aria-label="Durée d'enlèvement, secondes" /><span>s</span>
          </div>
        </fieldset>
        <fieldset class="champ champ-duree">
          <legend>Durée de livraison</legend>
          <div class="duree">
            <input type="number" name="minutes_livraison" min="0" step="1" value="0" required
                   aria-label="Durée de livraison, minutes" /><span>min</span>
            <input type="number" name="secondes_livraison" min="0" max="59" step="1" value="0" required
                   aria-label="Durée de livraison, secondes" /><span>s</span>
          </div>
        </fieldset>
      </div>
      <p id="message-ajout-livraison" class="message" role="status"></p>
      <button type="submit" class="bouton-principal">Ajouter la livraison</button>
    </form>
  `;

  const formulaire = zone.querySelector('#form-ajout-livraison');
  const message = zone.querySelector('#message-ajout-livraison');
  const boutonAjouter = formulaire.querySelector('button[type="submit"]');
  const boutonsRecherche = formulaire.querySelectorAll('.recherche button');
  // Intersections trouvées pour chaque adresse (null tant qu'aucune recherche n'a abouti).
  const intersections = { adresse_enlevement: null, adresse_livraison: null };

  /**
   * Mémorise l'intersection de `cible` et l'affiche sous le champ (rien si id = null).
   * @param {string} cible 'adresse_enlevement' ou 'adresse_livraison'
   * @param {number|null} id id de l'intersection trouvée
   */
  function choisirIntersection(cible, id) {
    intersections[cible] = id;
    const trouvee = formulaire.querySelector(`.adresse-trouvee[data-cible="${cible}"]`);
    trouvee.hidden = id === null;
    trouvee.textContent = id === null ? '' : `✓ Intersection ${id}`;
  }

  /**
   * Affiche un message sous le formulaire.
   * @param {string} texte
   * @param {string} [type] '' (neutre), 'success', 'warning' ou 'error' (classes de app.css)
   */
  function afficherMessage(texte, type = '') {
    message.textContent = texte;
    message.className = `message ${type}`.trim();
  }

  /**
   * Géocode le texte saisi pour `cible` (GET /api/geocode-node) et mémorise
   * l'intersection trouvée ; affiche l'erreur sinon.
   * @param {string} cible 'adresse_enlevement' ou 'adresse_livraison'
   */
  async function rechercherAdresse(cible) {
    const champTexte = formulaire.querySelector(`.recherche input[data-cible="${cible}"]`);
    const bouton = formulaire.querySelector(`.recherche button[data-cible="${cible}"]`);
    const texte = champTexte.value.trim();
    if (!texte) {
      afficherMessage('Saisissez une adresse à rechercher.', 'warning');
      return;
    }
    bouton.disabled = true;
    afficherMessage('Recherche de l\'adresse...');
    try {
      const node = await appelerApi(`${API}/geocode-node?${new URLSearchParams({ adresse: texte })}`);
      choisirIntersection(cible, node.id);
      afficherMessage('');
    } catch (e) {
      afficherMessage(`Erreur : ${e.message}`, 'error');
    } finally {
      bouton.disabled = boutonAjouter.disabled;
    }
  }

  boutonsRecherche.forEach(bouton =>
    bouton.addEventListener('click', () => rechercherAdresse(bouton.dataset.cible)));
  formulaire.querySelectorAll('.recherche input').forEach(champ => {
    // Entrée : lance la recherche au lieu d'envoyer le formulaire.
    champ.addEventListener('keydown', event => {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      rechercherAdresse(champ.dataset.cible);
    });
    // Texte modifié : l'intersection trouvée ne correspond plus.
    champ.addEventListener('input', () => choisirIntersection(champ.dataset.cible, null));
  });

  formulaire.addEventListener('submit', async (event) => {
    event.preventDefault();

    if (intersections.adresse_enlevement === null || intersections.adresse_livraison === null) {
      afficherMessage("Recherchez les deux adresses (bouton loupe) avant d'ajouter la livraison.", 'warning');
      return;
    }

    // Conversion des durées en secondes.
    const dureeEnlevement =
      formulaire.elements.minutes_enlevement.valueAsNumber * 60 +
      formulaire.elements.secondes_enlevement.valueAsNumber;

    const dureeLivraison =
      formulaire.elements.minutes_livraison.valueAsNumber * 60 +
      formulaire.elements.secondes_livraison.valueAsNumber;

    const livraison = {
      adresse_enlevement: intersections.adresse_enlevement,
      adresse_livraison: intersections.adresse_livraison,

      duree_enlevement: dureeEnlevement,

      duree_livraison: dureeLivraison
    };

    const params = new URLSearchParams(livraison);

    boutonAjouter.disabled = true;

    try {
      const demande = await appelerApi(
        `${API}/addNewDelivery?${params}`,
        { method: 'POST' }
      );

      afficherMessage('Livraison ajoutée avec succès.', 'success');

      formulaire.reset();
      choisirIntersection('adresse_enlevement', null);
      choisirIntersection('adresse_livraison', null);

      // Actualisation de la demande et de la liste des livraisons.
      try {
        await onAjout(demande);
      } catch (e) {
        afficherMessage(
          `Livraison ajoutée, mais impossible d'actualiser la liste : ${e.message}`, 'warning');
      }
    } catch (e) {
      afficherMessage(`Erreur : ${e.message}`, 'error');
    } finally {
      boutonAjouter.disabled = false;
    }
  });

  // Pas de demande chargée = rien à quoi ajouter : boutons désactivés.
  boutonAjouter.disabled = true;
  boutonsRecherche.forEach(b => { b.disabled = true; });
  afficherMessage('Chargez des livraisons pour pouvoir en ajouter.');

  return {
    /**
     * À appeler quand la demande change (nouvelle carte, nouvelles livraisons,
     * import) : active ou non les boutons et efface l'ancien message.
     * @param {boolean} actif true si une demande est chargée
     */
    activer(actif) {
      boutonAjouter.disabled = !actif;
      boutonsRecherche.forEach(b => { b.disabled = !actif; });
      afficherMessage(actif ? '' : 'Chargez des livraisons pour pouvoir en ajouter.');
    }
  };
}
