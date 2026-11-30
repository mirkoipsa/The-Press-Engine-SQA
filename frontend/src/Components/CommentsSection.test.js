import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import CommentsSection from './CommentsSection';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente CommentsSection.
 * Cubre los casos CP-FE-23 a CP-FE-27 de casos/casos.csv.
 */
describe('CommentsSection - Seguridad (CP-FE-23 a CP-FE-27)', () => {
  beforeEach(() => {
    global.fetch = jest.fn();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  function mockInitialLoad(comments = []) {
    global.fetch.mockResolvedValueOnce({ ok: true, json: async () => comments });
  }

  function postCalls() {
    return global.fetch.mock.calls.filter(([, options]) => options?.method === 'POST');
  }

  test('CP-FE-23 should_blockComment_when_noUser', async () => {
    mockInitialLoad();
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    const { container } = render(<CommentsSection postId="p1" user={null} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    fireEvent.submit(container.querySelector('form.comment-form'));

    expect(alertSpy).toHaveBeenCalledWith('Inicia sesión para comentar.');
    expect(postCalls()).toHaveLength(0);
  });

  test('CP-FE-24 should_notPost_when_commentBlank', async () => {
    mockInitialLoad();
    const user = { id: 'u1', name: 'Ana' };
    const { container } = render(<CommentsSection postId="p1" user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    userEvent.type(screen.getByPlaceholderText('Escribe un comentario...'), '   ');
    fireEvent.submit(container.querySelector('form.comment-form'));

    expect(await screen.findByText('El comentario no puede estar vacío.')).toBeInTheDocument();
    expect(postCalls()).toHaveLength(0);
  });

  test('CP-FE-25 should_trimCommentContent', async () => {
    mockInitialLoad();
    global.fetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ id: 'c1', postId: 'p1', userId: 'u1', userName: 'Ana', content: 'Hola' }),
    });
    const user = { id: 'u1', name: 'Ana' };
    const { container } = render(<CommentsSection postId="p1" user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    userEvent.type(screen.getByPlaceholderText('Escribe un comentario...'), '  Hola  ');
    fireEvent.submit(container.querySelector('form.comment-form'));

    await waitFor(() => expect(postCalls()).toHaveLength(1));
    const body = JSON.parse(postCalls()[0][1].body);
    expect(body.content).toBe('Hola');
  });

  // Defecto PACS D-03: el cliente envía userId/userName en el cuerpo (líneas 61-62); el
  // servidor debería derivar la identidad de la sesión autenticada, no confiar en el body.
  test('[DEFECTO] CP-FE-26 should_notSendIdentity_inCommentBody', async () => {
    mockInitialLoad();
    global.fetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ id: 'c1', postId: 'p1', userId: 'u1', userName: 'Ana', content: 'Hola' }),
    });
    const user = { id: 'u1', name: 'Ana' };
    const { container } = render(<CommentsSection postId="p1" user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    userEvent.type(screen.getByPlaceholderText('Escribe un comentario...'), 'Hola');
    fireEvent.submit(container.querySelector('form.comment-form'));

    await waitFor(() => expect(postCalls()).toHaveLength(1));
    const body = JSON.parse(postCalls()[0][1].body);
    expect(Object.keys(body)).not.toContain('userId');
    expect(Object.keys(body)).not.toContain('userName');
  });

  test('CP-FE-27 should_renderCommentAsText', async () => {
    const maliciousContent = '<img src=x onerror=alert(1)>';
    mockInitialLoad([
      { id: 'c1', postId: 'p1', userId: 'u1', userName: 'Ana', content: maliciousContent, createdAt: null },
    ]);
    const { container } = render(<CommentsSection postId="p1" user={null} />);

    expect(await screen.findByText(maliciousContent)).toBeInTheDocument();
    expect(container.querySelector('img')).toBeNull();
  });
});
