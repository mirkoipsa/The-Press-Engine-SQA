import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Register from './Register';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente Register.
 * Cubre los casos CP-FE-08 a CP-FE-10 de casos/casos.csv.
 */
describe('Register - Seguridad (CP-FE-08 a CP-FE-10)', () => {
  beforeEach(() => {
    global.fetch = jest.fn();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  function fillForm({ name = 'Ana', email = 'ana@mail.com', password, confirmPassword }) {
    userEvent.type(screen.getByPlaceholderText('Ingresa tu nombre'), name);
    userEvent.type(screen.getByPlaceholderText('ejemplo@correo.com'), email);
    userEvent.type(screen.getByPlaceholderText('Mínimo 8 caracteres'), password);
    userEvent.type(screen.getByPlaceholderText('Repite tu contraseña'), confirmPassword);
  }

  // fireEvent.submit despacha el evento 'submit' directamente sobre el <form>,
  // sin pasar por la validación nativa de restricciones del navegador (required/minLength),
  // de forma que se ejerce exactamente la lógica de validación de Register.js (líneas 41-48).
  async function submitForm(container) {
    await act(async () => {
      fireEvent.submit(container.querySelector('form'));
    });
  }

  test('CP-FE-08 should_blockSubmit_when_passwordsDiffer', async () => {
    const { container } = render(<Register />);

    fillForm({ password: 'Abcdef12', confirmPassword: 'Abcdef13' });
    await submitForm(container);

    expect(screen.getByText('Las contraseñas no coinciden')).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test('CP-FE-09 should_enforceMinPasswordLength8', async () => {
    global.fetch.mockResolvedValue({ ok: true, json: async () => ({ id: '1' }) });

    const { container: shortContainer, unmount: unmountShort } = render(<Register />);
    fillForm({ password: 'Abcdef1', confirmPassword: 'Abcdef1' });
    await submitForm(shortContainer);
    expect(screen.getByText('La contraseña debe tener al menos 8 caracteres')).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
    unmountShort();

    const { container: longContainer } = render(<Register />);
    fillForm({ password: 'Abcdef12', confirmPassword: 'Abcdef12' });
    await submitForm(longContainer);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));
  });

  test('[DEFECTO] CP-FE-10 should_rejectWeakPassword_inClient', async () => {
    global.fetch.mockResolvedValue({ ok: true, json: async () => ({ id: '1' }) });
    const { container } = render(<Register />);

    fillForm({ password: 'abcdefgh', confirmPassword: 'abcdefgh' });
    await submitForm(container);

    expect(global.fetch).not.toHaveBeenCalled();
  });
});
