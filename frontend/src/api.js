// Appels à l'API et gestion centralisée des erreurs.
//
// Le backend renvoie toutes ses erreurs au format :
//   { "erreur": { "code": "...", "message": "...", "details": {...} } }
// appelerApi les transforme en ErreurApi : le code sert à réagir à un cas
// précis (ex : 'CARTE_NON_CHARGEE'), le message s'affiche tel quel.

export const API = 'http://localhost:8080/api';

/** Erreur renvoyée par l'API (ou réseau injoignable : code 'RESEAU'). */
export class ErreurApi extends Error {
  /**
   * @param {string} code code métier (ex : 'CARTE_NON_CHARGEE')
   * @param {string} message texte affichable tel quel
   * @param {object} [details] données complémentaires du backend
   */
  constructor(code, message, details = {}) {
    super(message);
    this.code = code;
    this.details = details;
  }
}

/**
 * Appelle l'API et renvoie sa réponse JSON.
 * @param {string} url
 * @param {RequestInit} [options] options de fetch (méthode, corps...)
 * @returns {Promise<any>} le JSON de la réponse (null si elle est vide)
 * @throws {ErreurApi} si le backend est injoignable ou répond une erreur
 */
export async function appelerApi(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ErreurApi('RESEAU', "Impossible de contacter l'API (backend démarré ?)");
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const e = data?.erreur;
    throw new ErreurApi(
      e?.code ?? 'INCONNUE',
      e?.message ?? `Erreur ${response.status}`,
      e?.details
    );
  }
  return data;
}

/**
 * Comme appelerApi, mais pour une réponse fichier (ex. l'export XML).
 * Les erreurs, elles, arrivent toujours en JSON.
 * @param {string} url
 * @param {RequestInit} [options]
 * @returns {Promise<Blob>} le contenu du fichier
 * @throws {ErreurApi}
 */
export async function telechargerApi(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ErreurApi('RESEAU', "Impossible de contacter l'API (backend démarré ?)");
  }

  if (!response.ok) {
    const e = (await response.json().catch(() => null))?.erreur;
    throw new ErreurApi(
      e?.code ?? 'INCONNUE',
      e?.message ?? `Erreur ${response.status}`,
      e?.details
    );
  }
  return response.blob();
}
