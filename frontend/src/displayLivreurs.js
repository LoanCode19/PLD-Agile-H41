import './displayLivreurs.css';
import { API, appelerApi } from './api.js';
import { couleurCoursier } from './couleurs.js';
import { creerBoutonSupprimer } from './boutonSupprimer.js';

/**
 * Panneau « Livreurs » du tiroir : la liste des coursiers connus du backend
 * et, en bas, un formulaire pour en ajouter un.
 * Pas de bouton « Actualiser » : main.js resynchronise à l'ouverture de l'onglet
 * et au retour sur la page.
 * @param {HTMLElement} zone élément où dessiner le panneau
 * @param {object} rappels
 * @param {(coursiers: object[]) => void} [rappels.onChange] appelée à chaque fois que
 *   la liste est relue depuis le backend (démarrage, ajout, resynchronisation)
 * @param {(id: number) => void} [rappels.onDelete] appelée avec l'id du coursier à supprimer
 * @returns {{recharger: () => Promise<boolean>}}
 */
export function setupLivreurs(zone, { onChange, onDelete } = {}) {
  zone.innerHTML = `
    <ul id="livreur-table" class="livreur-liste defile"></ul>
    <form id="livreur-formulaire" class="livreur-formulaire" novalidate>
      <div class="livreur-form-titre">Ajouter un livreur</div>
      <div class="form-grille">
        <label class="champ">Prénom<input type="text" name="prenom" placeholder="Exemple : Marie" autocomplete="off" /></label>
        <label class="champ">Nom<input type="text" name="nom" placeholder="Exemple : Dupont" autocomplete="off" /></label>
      </div>
      <p id="livreur-message" class="message" role="status"></p>
      <button id="valider-livreurs" class="bouton-principal" type="submit">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>
        Ajouter
      </button>
    </form>
  `;

  const formulaire = zone.querySelector('#livreur-formulaire');
  const champPrenom = formulaire.elements.prenom;
  const champNom = formulaire.elements.nom;
  const validerLivreurs = zone.querySelector('#valider-livreurs');
  const livreurMessage = zone.querySelector('#livreur-message');
  const livreurTable = zone.querySelector('#livreur-table');

  // Derniers coursiers reçus du backend ({ id, prenom, nom, ... }).
  let coursiersConnus = [];

  /**
   * Affiche un message sous le formulaire.
   * @param {string} message
   * @param {string} [type] '' (neutre), 'success' ou 'error' (classes de app.css)
   */
  function afficherMessage(message, type = '') {
    livreurMessage.textContent = message;
    livreurMessage.className = `message ${type}`.trim();
  }

  /** Redessine la liste à partir de coursiersConnus. */
  function afficherTable() {
    livreurTable.replaceChildren();
    if (coursiersConnus.length === 0) {
      const vide = document.createElement('li');
      vide.className = 'vide';
      vide.textContent = 'Aucun livreur.';
      livreurTable.appendChild(vide);
      return;
    }
    coursiersConnus.forEach(coursier => {
      const row = document.createElement('li');
      row.className = 'livreur-row';

      const initiales = document.createElement('span');
      initiales.className = 'livreur-avatar';
      initiales.setAttribute('aria-hidden', 'true');
      // Même couleur que ses tournées sur la carte (liée à l'id du coursier).
      initiales.style.background = couleurCoursier(coursier.id);
      // Première lettre du prénom et du nom ('?' si les deux sont vides).
      initiales.textContent = `${coursier.prenom?.[0] ?? ''}${coursier.nom?.[0] ?? ''}`.toUpperCase() || '?';

      const texte = document.createElement('div');
      texte.className = 'livreur-texte';
      const name = document.createElement('div');
      name.className = 'livreur-nom';
      const nomComplet = `${coursier.prenom} ${coursier.nom}`.trim();
      name.textContent = nomComplet || '(sans nom)';
      const id = document.createElement('div');
      id.className = 'livreur-id';
      id.textContent = `#${String(coursier.id).padStart(4, '0')}`;
      texte.append(name, id);

      const supprimer = creerBoutonSupprimer(
        `Supprimer le coursier ${nomComplet || coursier.id}`, () => onDelete(coursier.id));

      row.append(initiales, texte, supprimer);
      livreurTable.appendChild(row);
    });
  }

  /**
   * Récupère la liste des coursiers du backend, l'affiche et appelle onChange.
   * @returns {Promise<boolean>} false si la requête a échoué (le message
   *   d'erreur est affiché)
   */
  async function chargerCoursiers() {
    try {
      coursiersConnus = await appelerApi(`${API}/coursiers`);
    } catch (error) {
      // Pas de carte côté backend (ex. il vient de redémarrer) : il n'a donc
      // plus aucun coursier. On vide la liste au lieu de garder l'ancienne.
      if (error.code !== 'CARTE_NON_CHARGEE') {
        afficherMessage(error.message, 'error');
        return false;
      }
      coursiersConnus = [];
    }
    afficherTable();
    onChange?.(coursiersConnus);
    return true;
  }

  formulaire.addEventListener('submit', async (event) => {
    event.preventDefault();
    const nouveau = { prenom: champPrenom.value.trim(), nom: champNom.value.trim() };

    // Le livreur doit avoir un prénom et un nom.
    const vide = [champPrenom, champNom].find(input => input.value.trim() === '');
    if (vide) {
      afficherMessage('Veuillez renseigner le prénom et le nom du livreur.', 'error');
      vide.focus();
      return;
    }

    // Pas deux fois la même personne (sans tenir compte des majuscules).
    const cle = c => `${c.prenom} ${c.nom}`.trim().toLowerCase();
    if (coursiersConnus.some(c => cle(c) === cle(nouveau))) {
      afficherMessage('Deux livreurs ne peuvent pas avoir le même prénom et nom.', 'error');
      return;
    }

    validerLivreurs.disabled = true;
    afficherMessage('Envoi en cours…');

    try {
      // Pas d'id : c'est le backend qui l'attribue.
      await appelerApi(`${API}/add-coursiers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify([nouveau])
      });

      formulaire.reset();
      // On relit la liste du backend pour afficher l'id qu'il a attribué.
      if (await chargerCoursiers()) {
        afficherMessage(`${nouveau.prenom} ${nouveau.nom} ajouté(e).`, 'success');
      }
      champPrenom.focus();
    } catch (error) {
      afficherMessage(error.message, 'error');
    } finally {
      validerLivreurs.disabled = false;
    }
  });

  // Liste chargée dès le démarrage (si le backend répond).
  chargerCoursiers();

  return {
    /**
     * Relit la liste depuis l'extérieur (ex. après un import).
     * @returns {Promise<boolean>} false si la requête a échoué
     */
    recharger() {
      afficherMessage('');
      return chargerCoursiers();
    }
  };
}
