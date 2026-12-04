// D-09: la URL base de la API sale de configuración (REACT_APP_API_URL), nunca
// fija en el código. En desarrollo (NODE_ENV === 'development', p. ej. `npm
// start`) cae a http://localhost:8080 si no se define la variable. Fuera de
// desarrollo (producción, o el entorno de test de Jest) cae a un dominio de
// documentación reservado (RFC 2606, nunca resuelve a nada real) solo para que
// el valor por defecto use HTTPS; en un despliegue real SIEMPRE debe definirse
// REACT_APP_API_URL con la URL HTTPS real del backend (ver README).
const DEFAULT_DEV_API_URL = 'http://localhost:8080';
const DEFAULT_FALLBACK_API_URL = 'https://api.example.com';

export const API_BASE_URL =
  process.env.REACT_APP_API_URL ||
  (process.env.NODE_ENV === 'development' ? DEFAULT_DEV_API_URL : DEFAULT_FALLBACK_API_URL);
