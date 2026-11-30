import React from 'react';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PanelAdmin from './PanelAdmin';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente PanelAdmin.
 * Cubre los casos CP-FE-44 a CP-FE-49 de casos/casos.csv.
 */
describe('PanelAdmin - Seguridad (CP-FE-44 a CP-FE-49)', () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  // Enruta cada llamada de fetch según la URL; "overrides" mapea un fragmento de URL a
  // la respuesta simulada. Lo que no coincide con ningún override responde vacío/ok.
  function mockFetchByUrl(overrides = {}) {
    global.fetch = jest.fn((url, options) => {
      const match = Object.entries(overrides).find(([key]) => url.includes(key));
      if (match) {
        const [, handler] = match;
        const response = typeof handler === 'function' ? handler(options) : handler;
        return Promise.resolve(response);
      }
      return Promise.resolve({ ok: true, json: async () => [], text: async () => '' });
    });
  }

  function putCallsTo(urlFragment) {
    return global.fetch.mock.calls.filter(
      ([url, options]) => url.includes(urlFragment) && options?.method === 'PUT'
    );
  }

  test('CP-FE-44 should_blockSelfModification', async () => {
    const selfUser = { id: 'a1', name: 'Admin', email: 'admin@mail.com', role: 'ADMIN', status: 'ACTIVE' };
    const otherUser = { id: 'u2', name: 'Otro', email: 'otro@mail.com', role: 'READER', status: 'ACTIVE' };
    mockFetchByUrl({ '/api/users': { ok: true, json: async () => [selfUser, otherUser] } });
    render(<PanelAdmin user={{ id: 'a1' }} />);

    userEvent.click(screen.getByRole('button', { name: /Gestión de Usuarios/i }));
    await screen.findByText('Admin');

    const selfRow = screen.getByText('Admin').closest('tr');
    const otherRow = screen.getByText('Otro').closest('tr');
    const selfButton = within(selfRow).getByRole('button', { name: 'No disponible' });
    const otherButton = within(otherRow).getByRole('button', { name: '🗑️ Eliminar Usuario' });

    expect(selfButton).toBeDisabled();
    expect(otherButton).not.toBeDisabled();
    expect(putCallsTo('/api/users/a1')).toHaveLength(0);
  });

  test.each([
    ['vacía', ''],
    ['solo espacios', '   '],
  ])('CP-FE-45 should_requireDeletionReason (razón %s)', async (_case, razon) => {
    const pendingPost = {
      id: 'p1', title: 'Noticia pendiente', authorName: 'Ana', category: 'POLITICA',
      createdAt: new Date().toISOString(), content: 'contenido',
    };
    mockFetchByUrl({ '/api/posts/pendientes': { ok: true, json: async () => [pendingPost] } });
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    render(<PanelAdmin user={{ id: 'a1' }} />);

    userEvent.click(screen.getByRole('button', { name: /Noticias Pendientes/i }));
    await screen.findByText('Noticia pendiente');

    if (razon) {
      userEvent.type(screen.getByPlaceholderText('Razón para eliminar la noticia'), razon);
    }
    userEvent.click(screen.getByRole('button', { name: /Eliminar Noticia/i }));

    expect(alertSpy).toHaveBeenCalledWith('Por favor, proporciona una razón para la eliminación');
    expect(putCallsTo('/api/posts/p1')).toHaveLength(0);
  });

  test('CP-FE-46 should_sendDeleteReason', async () => {
    const pendingPost = {
      id: 'p1', title: 'Noticia pendiente', authorName: 'Ana', category: 'POLITICA',
      createdAt: new Date().toISOString(), content: 'contenido',
    };
    mockFetchByUrl({
      '/api/posts/pendientes': { ok: true, json: async () => [pendingPost] },
      '/api/posts/p1': { ok: true, json: async () => ({}) },
    });
    jest.spyOn(window, 'alert').mockImplementation(() => {});
    render(<PanelAdmin user={{ id: 'a1' }} />);

    userEvent.click(screen.getByRole('button', { name: /Noticias Pendientes/i }));
    await screen.findByText('Noticia pendiente');

    userEvent.type(screen.getByPlaceholderText('Razón para eliminar la noticia'), 'Contenido falso');
    userEvent.click(screen.getByRole('button', { name: /Eliminar Noticia/i }));

    await waitFor(() => expect(putCallsTo('/api/posts/p1')).toHaveLength(1));
    const body = JSON.parse(putCallsTo('/api/posts/p1')[0][1].body);
    expect(body).toEqual({ status: 'REJECTED', deleteReason: 'Contenido falso' });
  });

  // Defecto PACS D-01: PanelAdmin no comprueba el rol del usuario; muestra sus controles
  // administrativos para cualquier usuario, sea o no ADMIN.
  test('[DEFECTO] CP-FE-47 should_denyAccess_when_userIsNotAdmin', async () => {
    mockFetchByUrl({});
    render(<PanelAdmin user={{ id: 'w1', role: 'WRITER' }} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    expect(screen.queryByRole('button', { name: /Gestión de Usuarios/i })).not.toBeInTheDocument();
  });

  test('CP-FE-48 should_updateApplicationAndRole_when_approved', async () => {
    const solicitud = {
      id: 's1', userId: 'r1', userName: 'Ana', userEmail: 'ana@mail.com',
      motivo: 'Quiero escribir', estado: 'pendiente', fechaSolicitud: new Date().toISOString(),
    };
    mockFetchByUrl({
      '/api/solicitudes/s1': { ok: true, json: async () => ({}) },
      '/api/solicitudes': { ok: true, json: async () => [solicitud] },
      '/api/users/r1/role': { ok: true, json: async () => ({}) },
    });
    jest.spyOn(window, 'alert').mockImplementation(() => {});
    render(<PanelAdmin user={{ id: 'a1' }} />);

    await screen.findByText('Ana');
    userEvent.click(screen.getByRole('button', { name: /Aprobar como Escritor/i }));

    await waitFor(() => expect(putCallsTo('/api/users/r1/role')).toHaveLength(1));
    const putCalls = global.fetch.mock.calls.filter(([, options]) => options?.method === 'PUT');
    expect(putCalls[0][0]).toContain('/api/solicitudes/s1');
    expect(putCalls[1][0]).toContain('/api/users/r1/role');
    expect(JSON.parse(putCalls[1][1].body)).toEqual({ role: 'WRITER' });
  });

  // Defecto PACS D-02: actualizarRolUsuario (y el resto de las peticiones del panel) no
  // agregan la cabecera Authorization; el backend no puede verificar quién administra.
  test('[DEFECTO] CP-FE-49 should_sendAuthorization_inAdminRequests', async () => {
    const reader = { id: 'r1', name: 'Ana', email: 'ana@mail.com', role: 'READER', status: 'ACTIVE' };
    mockFetchByUrl({
      '/api/users/r1/role': { ok: true, json: async () => ({}) },
      '/api/users': { ok: true, json: async () => [reader] },
    });
    jest.spyOn(window, 'alert').mockImplementation(() => {});
    render(<PanelAdmin user={{ id: 'a1', token: 'T0K3N' }} />);

    userEvent.click(screen.getByRole('button', { name: /Gestión de Usuarios/i }));
    await screen.findByText('Ana');
    userEvent.click(screen.getByRole('button', { name: /Hacer Escritor/i }));

    await waitFor(() => expect(putCallsTo('/api/users/r1/role')).toHaveLength(1));
    const [, options] = putCallsTo('/api/users/r1/role')[0];
    expect(options.headers.Authorization).toBeDefined();
  });
});
