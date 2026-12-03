/**
 * Wrapper sobre fetch que agrega la cabecera Authorization cuando hay token de
 * sesión disponible (D-02). Si no se pasa token, se comporta como fetch normal.
 *
 * @param {string} url
 * @param {Object} [options] Opciones estándar de fetch (method, body, headers...)
 * @param {string} [token] Token de sesión (user.token)
 */
export function authFetch(url, options = {}, token) {
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return fetch(url, { ...options, headers });
}

export default authFetch;
