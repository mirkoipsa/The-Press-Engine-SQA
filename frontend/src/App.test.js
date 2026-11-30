import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import App from './App';

/**
 * Suite de seguridad del Grupo 13 (SQA) para App (sesión y selección de cabecera por rol).
 * Cubre los casos CP-FE-14 a CP-FE-20 de casos/casos.csv.
 *
 * Los componentes hijos (cabeceras y NewsFeed) se simulan (jest.mock) para aislar la
 * lógica propia de App.js (lectura/escritura de sesión en localStorage y selección de
 * cabecera por rol) de su implementación real y de llamadas de red.
 */
jest.mock('./Components/HeaderNoLog', () => function MockHeaderNoLog(props) {
  return (
    <button onClick={() => props.onLoginSuccess({ user: { id: '1', role: 'READER' }, token: 'T0K3N' })}>
      mock-header-no-log
    </button>
  );
});
jest.mock('./Components/HeaderLogAdmin', () => () => <div>mock-header-admin</div>);
jest.mock('./Components/HeaderLogWriter', () => () => <div>mock-header-writer</div>);
jest.mock('./Components/HeaderLogLector', () => function MockHeaderLogLector(props) {
  return (
    <div>
      mock-header-lector
      <button onClick={props.onLogout}>mock-logout</button>
      <button
        onClick={() => props.onSolicitudTrabajo({ userId: props.user?.id, motivo: 'Quiero escribir' })}
      >
        mock-solicitud-trabajo
      </button>
    </div>
  );
});
jest.mock('./Components/NewsFeed', () => () => <div>mock-news-feed</div>);

describe('App - Seguridad (CP-FE-14 a CP-FE-22)', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  // Defecto PACS D-15: App guarda toda la sesión (incluido el token) tal cual en
  // localStorage, expuesto a robo vía XSS.
  test('[DEFECTO] CP-FE-14 should_notPersistToken_inLocalStorage', async () => {
    render(<App />);

    await act(async () => {
      fireEvent.click(screen.getByText('mock-header-no-log'));
    });

    expect(localStorage.getItem('tpe-session')).not.toContain('T0K3N');
  });

  test('CP-FE-15 should_ignoreCorruptSession', () => {
    localStorage.setItem('tpe-session', '{no-es-json');

    expect(() => render(<App />)).not.toThrow();
    expect(screen.getByText('mock-header-no-log')).toBeInTheDocument();
  });

  test('CP-FE-16 should_showVisitorHeader_whenNoSession', () => {
    render(<App />);

    expect(screen.getByText('mock-header-no-log')).toBeInTheDocument();
    expect(screen.queryByText('mock-header-admin')).not.toBeInTheDocument();
    expect(screen.queryByText('mock-header-writer')).not.toBeInTheDocument();
    expect(screen.queryByText('mock-header-lector')).not.toBeInTheDocument();
  });

  test('CP-FE-17 should_showAdminHeader_forAdminRole', () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '1', role: 'ADMIN' }, token: 't' }));

    render(<App />);

    expect(screen.getByText('mock-header-admin')).toBeInTheDocument();
  });

  test('CP-FE-18 should_showWriterHeader_forWriterRole', () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '2', role: 'WRITER' }, token: 't' }));

    render(<App />);

    expect(screen.getByText('mock-header-writer')).toBeInTheDocument();
  });

  test('CP-FE-19 should_showReaderHeader_forReaderRole', () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '3', role: 'READER' }, token: 't' }));

    render(<App />);

    expect(screen.getByText('mock-header-lector')).toBeInTheDocument();
    expect(screen.queryByText('mock-header-admin')).not.toBeInTheDocument();
    expect(screen.queryByText('mock-header-writer')).not.toBeInTheDocument();
  });

  // Defecto PACS D-01/D-15: App.js toma el rol tal cual del objeto guardado en
  // localStorage, sin validar la sesión/token contra el servidor; una sesión
  // falsificada con role='ADMIN' concede igualmente la cabecera de administrador.
  test('[DEFECTO] CP-FE-20 should_notTrustRoleFromLocalStorage', () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: 'x', role: 'ADMIN' }, token: 'falso' }));

    render(<App />);

    expect(screen.queryByText('mock-header-admin')).not.toBeInTheDocument();
  });

  test('CP-FE-21 should_clearSession_onLogout', async () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '3', role: 'READER' }, token: 't' }));
    render(<App />);
    expect(screen.getByText('mock-header-lector')).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(screen.getByText('mock-logout'));
    });

    expect(localStorage.getItem('tpe-session')).toBeNull();
    expect(screen.getByText('mock-header-no-log')).toBeInTheDocument();
  });

  // Defecto PACS D-02: handleSolicitudTrabajo (App.js:62-70) no agrega la cabecera
  // Authorization a la petición; el backend no tiene forma de verificar quién la envía.
  test('[DEFECTO] CP-FE-22 should_sendAuthorizationHeader_inSolicitud', async () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '3', role: 'READER' }, token: 'T0K3N' }));
    global.fetch = jest.fn().mockResolvedValue({ ok: true, text: async () => '' });
    jest.spyOn(window, 'alert').mockImplementation(() => {});
    render(<App />);

    await act(async () => {
      fireEvent.click(screen.getByText('mock-solicitud-trabajo'));
    });

    expect(global.fetch).toHaveBeenCalledTimes(1);
    const [, options] = global.fetch.mock.calls[0];
    expect(options.headers.Authorization).toBeDefined();
  });
});
