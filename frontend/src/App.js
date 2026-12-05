import { useEffect, useState } from 'react';
import HeaderNoLog from './Components/HeaderNoLog';
import HeaderLogLector from './Components/HeaderLogLector';
import HeaderLogWriter from './Components/HeaderLogWriter';
import HeaderLogAdmin from './Components/HeaderLogAdmin';
import NewsFeed from './Components/NewsFeed';
import { authFetch } from './api/authFetch';
import './App.css';

/**
 * Main application component responsible for choosing the correct header based
 * on the authenticated user's role and rendering the news feed. The user
 * session is persisted in localStorage under the key `tpe-session`.
 */
function App() {
  // Load session from localStorage on first render. D-15 (seguimiento): como el
  // token nunca se persiste (ver más abajo), una sesión restaurada sin token no es
  // una sesión autenticada real — se descarta por completo (se cierra sesión) en
  // vez de mostrar al usuario como logueado mientras las peticiones autenticadas
  // fallarían. Tras recargar la página, hay que volver a iniciar sesión.
  const [session, setSession] = useState(() => {
    const stored = localStorage.getItem('tpe-session');
    if (!stored) return null;
    try {
      const parsed = JSON.parse(stored);
      if (!parsed?.token) {
        localStorage.removeItem('tpe-session');
        return null;
      }
      return parsed;
    } catch (error) {
      console.error('No se pudo parsear la sesión almacenada', error);
      return null;
    }
  });
  // Selected section is fixed to 'noticias' for now; could expand later
  const [selectedSection] = useState('noticias');
  // Rol confirmado por el servidor para la sesión actual (ADMIN/WRITER); null
  // mientras no se haya verificado o si la verificación falló/no coincide. El rol
  // guardado en localStorage no es confiable por sí solo (D-01): se puede editar a
  // mano, así que la cabecera de administrador/escritor solo se muestra tras
  // confirmarlo contra el servidor.
  const [verifiedRole, setVerifiedRole] = useState(null);

  // Keep localStorage in sync with session state. D-15: el token NO se persiste
  // (localStorage es legible por cualquier script si hay XSS); solo se guarda el
  // usuario. El token vive únicamente en memoria (estado de React) durante la
  // sesión de la pestaña; tras recargar la página, la sesión se restaura sin
  // token y la verificación de rol (ADMIN/WRITER) fallará hasta volver a iniciar
  // sesión (riesgo residual aceptado, ver README).
  useEffect(() => {
    if (session) {
      localStorage.setItem('tpe-session', JSON.stringify({ user: session.user }));
    } else {
      localStorage.removeItem('tpe-session');
    }
  }, [session]);

  // Verifica contra el servidor el rol de sesiones ADMIN/WRITER antes de confiar en
  // ellas. Las sesiones READER no necesitan verificación: ya son el nivel de
  // privilegio más bajo, así que no hay nada que "elevar" indebidamente.
  useEffect(() => {
    const role = session?.user?.role;
    if (role !== 'ADMIN' && role !== 'WRITER') {
      setVerifiedRole(null);
      return undefined;
    }
    let cancelled = false;
    (async () => {
      try {
        const response = await authFetch(
          `http://localhost:8080/api/users/${session.user.id}`,
          {},
          session.token
        );
        const data = response && response.ok ? await response.json() : null;
        if (!cancelled) {
          setVerifiedRole(data && data.role === role ? data.role : null);
        }
      } catch (error) {
        if (!cancelled) setVerifiedRole(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [session?.user?.id, session?.user?.role, session?.token]);

  /**
   * Handle successful login from the Login component. Stores the returned
   * session (containing user information and token) into state.
   *
   * @param {Object} loginPayload Session data returned from backend
   */
  const handleLogin = (loginPayload) => {
    setSession(loginPayload);
  };

  /**
   * Clear the current session on logout.
   */
  const handleLogout = () => {
    setSession(null);
  };

  /**
   * Submit a writer request on behalf of a reader. This is passed down
   * to the HeaderLogLector component and executed when the reader
   * completes the application form.
   *
   * @param {Object} solicitud The request payload with user id, name, email and motivo
   */
  const handleSolicitudTrabajo = async (solicitud) => {
    try {
      const response = await authFetch('http://localhost:8080/api/solicitudes', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(solicitud),
      }, session?.token);

      if (!response.ok) {
        const message = await response.text();
        throw new Error(message || 'No se pudo registrar la solicitud');
      }

      alert('✅ ¡Solicitud enviada! Te notificaremos cuando sea revisada.');
    } catch (error) {
      alert(error.message);
    }
  };

  /**
   * Determine which header to display based on the current user's role.
   * For unauthenticated users, show the login/register header. The
   * appropriate header passes down event handlers for login and logout.
   */
  const getHeaderForRole = () => {
    if (!session) {
      return (
        <HeaderNoLog
          onLoginSuccess={handleLogin}
        />
      );
    }

    const currentUser = { ...session.user, token: session.token };
    const role = session.user.role;

    if (role === 'ADMIN' && verifiedRole === 'ADMIN') {
      return (
        <HeaderLogAdmin
          user={currentUser}
          onLogout={handleLogout}
        />
      );
    }
    if (role === 'WRITER' && verifiedRole === 'WRITER') {
      return (
        <HeaderLogWriter
          user={currentUser}
          onLogout={handleLogout}
        />
      );
    }
    // READER, o ADMIN/WRITER aún no verificado (o cuya verificación falló): se
    // muestra la cabecera de menor privilegio en vez de confiar en el rol crudo.
    return (
      <HeaderLogLector
        user={currentUser}
        onLogout={handleLogout}
        onSolicitudTrabajo={handleSolicitudTrabajo}
      />
    );
  };

  return (
    <div className="App">
      {getHeaderForRole()}
      <main className="app-content">
        {/* Always render the news feed. Pass the current user down so
            comments and other user‑specific features can be shown */}
        {selectedSection === 'noticias' ? <NewsFeed user={session?.user ?? null} /> : null}
      </main>
    </div>
  );
}

export default App;