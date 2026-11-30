import React from 'react';
import { render, screen, fireEvent, act, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PanelEscritor from './PanelEscritor';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente PanelEscritor.
 * Cubre los casos CP-FE-37 a CP-FE-40 de casos/casos.csv.
 */
describe('PanelEscritor - Seguridad (CP-FE-37 a CP-FE-40)', () => {
  const user = { id: 'w1', name: 'Ana' };

  beforeEach(() => {
    global.fetch = jest.fn();
    // El montaje dispara fetchPosts() (GET /api/posts/escritor/{id}); se simula vacío.
    global.fetch.mockResolvedValueOnce({ ok: true, json: async () => [] });
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  function postCalls() {
    return global.fetch.mock.calls.filter(([url, options]) =>
      url === 'http://localhost:8080/api/posts' && options?.method === 'POST');
  }

  async function fillRequiredFields({ title = 'Título', content = 'Contenido', category = 'POLITICA' } = {}) {
    if (title) userEvent.type(screen.getByPlaceholderText('Título de la noticia'), title);
    if (content) userEvent.type(screen.getByPlaceholderText('Escribe el contenido de la noticia aquí...'), content);
    if (category) userEvent.selectOptions(screen.getByRole('combobox'), category);
  }

  // fireEvent.submit evita depender del bloqueo nativo de los atributos required del
  // formulario, ejerciendo directamente la validación de handleCreatePost (líneas 109-114).
  async function submitForm(container) {
    await act(async () => {
      fireEvent.submit(container.querySelector('form.post-form'));
    });
  }

  test('CP-FE-37 should_rejectInvalidImage_inWriterPanel', async () => {
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    const { container } = render(<PanelEscritor user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    const imageInput = container.querySelector('#image-upload');

    const pdfFile = new File(['contenido'], 'a.pdf', { type: 'application/pdf' });
    await act(async () => {
      fireEvent.change(imageInput, { target: { files: [pdfFile] } });
    });
    expect(alertSpy).toHaveBeenCalledWith('Por favor, selecciona solo archivos de imagen');
    expect(container.querySelector('.image-preview')).toBeNull();

    const bigImage = new File([new ArrayBuffer(5 * 1024 * 1024 + 1)], 'grande.png', { type: 'image/png' });
    await act(async () => {
      fireEvent.change(imageInput, { target: { files: [bigImage] } });
    });
    expect(alertSpy).toHaveBeenCalledWith('La imagen debe ser menor a 5MB');
    expect(container.querySelector('.image-preview')).toBeNull();
  });

  test.each([
    ['sin título', { title: '' }],
    ['sin contenido', { content: '' }],
    ['sin categoría', { category: '' }],
  ])('CP-FE-38 should_blockPost_when_requiredFieldMissing (%s)', async (_case, overrides) => {
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    const { container } = render(<PanelEscritor user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    await fillRequiredFields(overrides);
    await submitForm(container);

    expect(alertSpy).toHaveBeenCalledWith('Por favor, completa todos los campos obligatorios');
    expect(postCalls()).toHaveLength(0);
  });

  // Defecto PACS D-03: el body de POST /api/posts incluye authorId/authorName tomados
  // del usuario en el cliente; el servidor debería derivarlos de la sesión autenticada.
  test('[DEFECTO] CP-FE-39 should_notSendAuthorIdentity_inPostBody', async () => {
    jest.spyOn(window, 'alert').mockImplementation(() => {});
    global.fetch.mockResolvedValueOnce({ ok: true, json: async () => ({ id: 'p1' }) });
    // Tras un POST exitoso, el componente vuelve a llamar fetchPosts(); se cubre esa
    // llamada adicional con una respuesta por defecto para no dejarla sin mockear.
    global.fetch.mockResolvedValue({ ok: true, json: async () => [] });
    const { container } = render(<PanelEscritor user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    await fillRequiredFields();
    await submitForm(container);

    await waitFor(() => expect(postCalls()).toHaveLength(1));
    const body = JSON.parse(postCalls()[0][1].body);
    expect(Object.keys(body)).not.toContain('authorId');
    expect(Object.keys(body)).not.toContain('authorName');
  });

  test('CP-FE-40 should_confirmPostSentForReview', async () => {
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    global.fetch.mockResolvedValueOnce({ ok: true, json: async () => ({ id: 'p1' }) });
    global.fetch.mockResolvedValueOnce({ ok: true, json: async () => [] });
    const { container } = render(<PanelEscritor user={user} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));

    await fillRequiredFields();
    await submitForm(container);

    await waitFor(() => expect(alertSpy).toHaveBeenCalledWith('✅ Noticia enviada para revisión'));
  });
});
