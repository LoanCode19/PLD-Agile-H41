// Couleurs des coursiers, partagées par la carte et le panneau Livraisons.
// La couleur dépend de l'id du coursier (et non de sa position dans une
// liste) : un coursier garde la même couleur partout et d'un calcul à l'autre.

// Gris des points qu'aucun coursier ne prend en charge.
export const GRIS = '#9e9e9e';

// Une couleur par coursier (on reboucle si on dépasse la liste).
const COULEURS = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#008080', '#9a6324', '#800000'];

/**
 * Couleur d'un coursier. Les ids commencent à 1 : le coursier 1 a la première couleur.
 * @param {number} idCoursier
 * @returns {string} couleur CSS (#rrggbb)
 */
export function couleurCoursier(idCoursier) {
  const n = COULEURS.length;
  // Modulo toujours positif (en JS, -1 % 8 vaut -1), pour rester dans la liste.
  return COULEURS[(((idCoursier - 1) % n) + n) % n];
}
