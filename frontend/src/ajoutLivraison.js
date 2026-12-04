import { API, appelerApi } from './api.js';

// Deuxième ligne sous une adresse : on tape une adresse texte, le backend la
// géocode et renvoie l'intersection la plus proche, dont l'id remplit le
// champ `cible` (adresse_enlevement ou adresse_livraison).
const ICONE_LOUPE =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" ' +
  'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>';
const ligneRecherche = (cible, libelle) => `
  <div class="champ recherche-adresse">
    <div class="recherche">
      <input type="text" data-cible="${cible}" placeholder="ou rechercher une adresse"
             aria-label="Rechercher l'adresse ${libelle}" />
      <button type="button" class="bouton-secondaire" data-cible="${cible}"
              title="Rechercher" aria-label="Rechercher l'adresse ${libelle}">${ICONE_LOUPE}</button>
    </div>
  </div>`;

// Formulaire « Ajouter une livraison », affiché dans le panneau Livraisons
// sous un <details>. `onAjout(demande)` est appelé avec la demande renvoyée
// par le backend après un ajout réussi (pour actualiser l'affichage).
export function setupAjoutLivraison(zone, onAjout = () => {}) {
  zone.innerHTML = `
    <form id="form-ajout-livraison" class="ajout-formulaire">
      <div class="form-grille">
        <label class="champ">
          Adresse d'enlèvement
          <input type="number" name="adresse_enlevement" min="1" step="1" required />
        </label>
        <label class="champ">
          Adresse de livraison
          <input type="number" name="adresse_livraison" min="1" step="1" required />
        </label>
        ${ligneRecherche('adresse_enlevement', "d'enlèvement")}
        ${ligneRecherche('adresse_livraison', 'de livraison')}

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

  // type : '' (neutre), 'success', 'warning' ou 'error' (classes de app.css).
  function afficherMessage(texte, type = '') {
    message.textContent = texte;
    message.className = `message ${type}`.trim();
  }

  // Géocode le texte saisi pour `cible` et remplit le champ avec l'id de
  // l'intersection trouvée (GET /api/geocode-node).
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
      formulaire.elements[cible].value = node.id;
      afficherMessage(`Adresse trouvée : intersection ${node.id}.`, 'success');
    } catch (e) {
      afficherMessage(`Erreur : ${e.message}`, 'error');
    } finally {
      bouton.disabled = boutonAjouter.disabled;
    }
  }

  boutonsRecherche.forEach(bouton =>
    bouton.addEventListener('click', () => rechercherAdresse(bouton.dataset.cible)));
  // Entrée dans un champ de recherche : lance la recherche au lieu d'envoyer le formulaire.
  formulaire.querySelectorAll('.recherche input').forEach(champ =>
    champ.addEventListener('keydown', event => {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      rechercherAdresse(champ.dataset.cible);
    }));

  formulaire.addEventListener('submit', async (event) => {
    event.preventDefault();

    // Conversion des durées en secondes.
    const dureeEnlevement =
      formulaire.elements.minutes_enlevement.valueAsNumber * 60 +
      formulaire.elements.secondes_enlevement.valueAsNumber;

    const dureeLivraison =
      formulaire.elements.minutes_livraison.valueAsNumber * 60 +
      formulaire.elements.secondes_livraison.valueAsNumber;

    const livraison = {
      adresse_enlevement:
        formulaire.elements.adresse_enlevement.valueAsNumber,

      adresse_livraison:
        formulaire.elements.adresse_livraison.valueAsNumber,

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

  // À appeler quand la demande change (nouvelle carte, nouvelles livraisons,
  // import) : active ou non les boutons et efface l'ancien message.
  return {
    activer(actif) {
      boutonAjouter.disabled = !actif;
      boutonsRecherche.forEach(b => { b.disabled = !actif; });
      afficherMessage(actif ? '' : 'Chargez des livraisons pour pouvoir en ajouter.');
    }
  };
}
