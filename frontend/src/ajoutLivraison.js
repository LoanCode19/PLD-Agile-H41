import { API, appelerApi } from './api.js';

export function setupAjoutLivraison(zone) {
  // Affiché dans le panneau Livraisons, sous un <details> « Ajouter une livraison ».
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
        <label class="champ">
          Durée d'enlèvement (s)
          <input type="number" name="duree_enlevement" min="0" step="1" required />
        </label>
        <label class="champ">
          Durée de livraison (s)
          <input type="number" name="duree_livraison" min="0" step="1" required />
        </label>
      </div>
      <p id="message-ajout-livraison" class="message"></p>
      <button type="submit" class="bouton-principal">Ajouter la livraison</button>
    </form>
  `;

  const formulaire = zone.querySelector('#form-ajout-livraison');
  const message = zone.querySelector('#message-ajout-livraison');
  const boutonAjouter = formulaire.querySelector('button');

  formulaire.addEventListener('submit', async (event) => {
    event.preventDefault();

    const livraison = {
      adresse_enlevement:
        formulaire.elements.adresse_enlevement.valueAsNumber,

      adresse_livraison:
        formulaire.elements.adresse_livraison.valueAsNumber,

      duree_enlevement:
        formulaire.elements.duree_enlevement.valueAsNumber,

      duree_livraison:
        formulaire.elements.duree_livraison.valueAsNumber
    };

    boutonAjouter.disabled = true;

    try {
      // URL provisoire, à confirmer avec le backend.
      await appelerApi(`${API}/add-livraison`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(livraison)
      });

      message.textContent = 'Livraison ajoutée avec succès.';
      message.style.color = 'green';

      formulaire.reset();
    } catch (e) {
      message.textContent = `Erreur : ${e.message}`;
      message.style.color = 'red';
    } finally {
      boutonAjouter.disabled = false;
    }
  });
}