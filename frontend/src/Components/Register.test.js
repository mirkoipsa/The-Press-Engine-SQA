import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Register from './Register';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente Register.
 * Cubre los casos CP-FE-08 a CP-FE-13 de casos/casos.csv.
 */
describe('Register - Seguridad (CP-FE-08 a CP-FE-13)', () => {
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

  test('CP-FE-11 should_maskBothPasswordInputs', () => {
    const { container } = render(<Register />);

    expect(container.querySelectorAll('input[type=password]')).toHaveLength(2);
  });

  test('CP-FE-12 should_callOnRegisterAndClearForm_when_registerSucceeds', async () => {
    const data = { id: '1', name: 'Ana', email: 'ana@mail.com' };
    global.fetch.mockResolvedValue({ ok: true, json: async () => data });
    const onRegister = jest.fn();
    const { container } = render(<Register onRegister={onRegister} />);

    fillForm({ password: 'Abcdef12', confirmPassword: 'Abcdef12' });
    await submitForm(container);

    await waitFor(() => expect(onRegister).toHaveBeenCalledWith(data));
    expect(screen.getByPlaceholderText('Mínimo 8 caracteres')).toHaveValue('');
    expect(screen.getByPlaceholderText('Repite tu contraseña')).toHaveValue('');
  });

  test('CP-FE-13 should_showServerError_when_registerFails', async () => {
    global.fetch.mockResolvedValue({
      ok: false,
      status: 400,
      json: async () => ({ message: 'El correo ya se encuentra registrado' }),
    });
    const onRegister = jest.fn();
    const { container } = render(<Register onRegister={onRegister} />);

    fillForm({ password: 'Abcdef12', confirmPassword: 'Abcdef12' });
    await submitForm(container);

    expect(await screen.findByText('El correo ya se encuentra registrado')).toBeInTheDocument();
    expect(onRegister).not.toHaveBeenCalled();
  });
});
