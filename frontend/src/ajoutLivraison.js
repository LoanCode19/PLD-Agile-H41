import { API, appelerApi } from './api.js';

export function setupAjoutLivraison(zone) {
  zone.innerHTML = `
    <section>
      <h2>Ajouter une livraison</h2>

      <form id="form-ajout-livraison">
        <label>
          Adresse d'enlèvement :
          <input type="number" name="adresse_enlevement"
                 min="1" step="1" required />
        </label>
        <br><br>

        <label>
          Adresse de livraison :
          <input type="number" name="adresse_livraison"
                 min="1" step="1" required />
        </label>
        <br><br>

        <label>
          Durée d'enlèvement (secondes) :
          <input type="number" name="duree_enlevement"
                 min="0" step="1" required />
        </label>
        <br><br>

        <label>
          Durée de livraison (secondes) :
          <input type="number" name="duree_livraison"
                 min="0" step="1" required />
        </label>
        <br><br>

        <button type="submit">Ajouter la livraison</button>
      </form>

      <p id="message-ajout-livraison"></p>
    </section>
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