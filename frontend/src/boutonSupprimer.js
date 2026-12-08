// Bouton « corbeille » commun aux listes Livraisons et Livreurs.
const ICONE_CORBEILLE =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
  'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<path d="M3 6h18"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>' +
  '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>';

/**
 * Crée un bouton corbeille.
 * @param {string} titre infobulle et libellé accessible du bouton
 * @param {Function} onClick appelée au clic
 * @returns {HTMLButtonElement}
 */
export function creerBoutonSupprimer(titre, onClick) {
  const bouton = document.createElement('button');
  bouton.type = 'button';
  bouton.className = 'bouton-supprimer';
  bouton.innerHTML = ICONE_CORBEILLE; // icône fixe, pas de donnée externe
  bouton.title = titre;
  bouton.setAttribute('aria-label', titre);
  bouton.addEventListener('click', onClick);
  return bouton;
}
