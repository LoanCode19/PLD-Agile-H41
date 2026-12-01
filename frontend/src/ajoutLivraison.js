import { API, appelerApi } from './api.js';

export function setupAjoutLivraison(zone, onAjout = () => {}) {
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

        <div>
          Durée d'enlèvement :
          <input type="number" name="minutes_enlevement"
                 min="0" step="1" value="0" required />
          min

          <input type="number" name="secondes_enlevement"
                 min="0" max="59" step="1" value="0" required />
          s
        </div>
        <br>

        <div>
          Durée de livraison :
          <input type="number" name="minutes_livraison"
                 min="0" step="1" value="0" required />
          min

          <input type="number" name="secondes_livraison"
                 min="0" max="59" step="1" value="0" required />
          s
        </div>
        <br>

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

      message.textContent = 'Livraison ajoutée avec succès.';
      message.style.color = 'green';

      formulaire.reset();

      // Actualisation de la demande et de la liste des livraisons.
      try {
        await onAjout(demande);
      } catch (e) {
        message.textContent =
          `Livraison ajoutée, mais impossible d'actualiser la liste : ${e.message}`;
        message.style.color = 'orange';
      }
    } catch (e) {
      message.textContent = `Erreur : ${e.message}`;
      message.style.color = 'red';
    } finally {
      boutonAjouter.disabled = false;
    }
  });
}