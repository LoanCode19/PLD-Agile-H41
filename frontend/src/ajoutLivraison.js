import { API, appelerApi } from './api.js';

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
  const boutonAjouter = formulaire.querySelector('button');

  // type : '' (neutre), 'success', 'warning' ou 'error' (classes de app.css).
  function afficherMessage(texte, type = '') {
    message.textContent = texte;
    message.className = `message ${type}`.trim();
  }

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

  // Pas de demande chargée = rien à quoi ajouter : bouton désactivé.
  boutonAjouter.disabled = true;
  afficherMessage('Chargez des livraisons pour pouvoir en ajouter.');

  // À appeler quand la demande change (nouvelle carte, nouvelles livraisons,
  // import) : active ou non le bouton et efface l'ancien message.
  return {
    activer(actif) {
      boutonAjouter.disabled = !actif;
      afficherMessage(actif ? '' : 'Chargez des livraisons pour pouvoir en ajouter.');
    }
  };
}
