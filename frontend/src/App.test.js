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

  // Nota sobre este caso de prueba (test(CP-FE-17)): la redacción original afirmaba
  // sincrónicamente (sin await/act/waitFor, sin mockear fetch) que una sesión ADMIN
  // restaurada desde localStorage mostraba la cabecera de administrador de
  // inmediato. Eso es exactamente lo que D-01/CP-FE-20 corrige: el rol crudo de
  // localStorage ya no se muestra sin verificarlo contra el servidor, y esa
  // verificación es asíncrona por naturaleza (una petición HTTP). Se mantiene la
  // misma expectativa final (sesión legítima con rol ADMIN -> cabecera admin), solo
  // que ahora se mockea la verificación (GET /api/users/{id}) y se espera su
  // resolución con findByText, en vez de asumirla sincrónica.
  test('CP-FE-17 should_showAdminHeader_forAdminRole', async () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '1', role: 'ADMIN' }, token: 't' }));
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ id: '1', role: 'ADMIN' }),
    });

    render(<App />);

    expect(await screen.findByText('mock-header-admin')).toBeInTheDocument();
  });

  // Mismo ajuste que CP-FE-17 (ver nota arriba), para el rol WRITER.
  test('CP-FE-18 should_showWriterHeader_forWriterRole', async () => {
    localStorage.setItem('tpe-session', JSON.stringify({ user: { id: '2', role: 'WRITER' }, token: 't' }));
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ id: '2', role: 'WRITER' }),
    });

    render(<App />);

    expect(await screen.findByText('mock-header-writer')).toBeInTheDocument();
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
  test('CP-FE-22 should_sendAuthorizationHeader_inSolicitud', async () => {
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
