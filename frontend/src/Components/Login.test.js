import React from 'react';
import { render, screen, waitFor, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Login from './Login';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente Login.
 * Cubre los casos CP-FE-01 a CP-FE-07 de casos/casos.csv.
 */
describe('Login - Seguridad (CP-FE-01 a CP-FE-07)', () => {
  beforeEach(() => {
    global.fetch = jest.fn();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  function fillCredentials(email, password) {
    if (email) userEvent.type(screen.getByPlaceholderText('ejemplo@correo.com'), email);
    if (password) userEvent.type(screen.getByPlaceholderText('Ingresa tu contraseña'), password);
  }

  function submitButton() {
    return screen.getByRole('button', { name: /Iniciar Sesión/i });
  }

  async function clickSubmit() {
    await act(async () => {
      userEvent.click(submitButton());
    });
  }

  async function waitForLoadingToFinish() {
    await waitFor(() => expect(submitButton()).toHaveTextContent('Iniciar Sesión'));
  }

  test('CP-FE-01 should_maskPasswordInput', () => {
    const { container } = render(<Login />);

    const passwordInput = container.querySelector('input[name="password"]');

    expect(passwordInput).toHaveAttribute('type', 'password');
  });

  test('CP-FE-02 should_callOnLoginAndClearForm_when_loginSucceeds', async () => {
    const sessionData = { user: { id: '1', email: 'ana@mail.com' }, token: 'abc123' };
    global.fetch.mockResolvedValue({
      ok: true,
      json: async () => sessionData,
    });
    const onLogin = jest.fn();
    render(<Login onLogin={onLogin} />);

    fillCredentials('ana@mail.com', 'Abcdef12');
    await clickSubmit();

    await waitFor(() => expect(onLogin).toHaveBeenCalledWith(sessionData));
    expect(screen.getByPlaceholderText('ejemplo@correo.com')).toHaveValue('');
    expect(screen.getByPlaceholderText('Ingresa tu contraseña')).toHaveValue('');
  });

  test('CP-FE-03 should_showError_when_credentialsInvalid', async () => {
    global.fetch.mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ message: 'Credenciales incorrectas' }),
    });
    const onLogin = jest.fn();
    render(<Login onLogin={onLogin} />);

    fillCredentials('ana@mail.com', 'Incorrecta1');
    await clickSubmit();

    expect(await screen.findByText('Credenciales incorrectas')).toBeInTheDocument();
    expect(onLogin).not.toHaveBeenCalled();
  });

  test('CP-FE-04 should_showGenericMessage_when_networkFails', async () => {
    global.fetch.mockRejectedValue(new Error('Failed to fetch'));
    render(<Login />);

    fillCredentials('ana@mail.com', 'Abcdef12');
    await clickSubmit();

    expect(await screen.findByText('Error de conexión con el servidor')).toBeInTheDocument();
    expect(screen.queryByText('Failed to fetch')).toBeNull();
  });

  // OBSERVACIÓN: el input de correo (Login.js:82-89) sí tiene type="email" y required,
  // que es la restricción que en un navegador real bloquea el envío del formulario con
  // correo vacío o mal formado. Sin embargo, jsdom 16.7.0 (el que usa react-scripts 5 /
  // Jest en este proyecto) no implementa el paso de "validar restricciones
  // interactivamente" que los navegadores sí ejecutan antes de disparar el evento submit
  // (HTMLFormElement-impl.js: _doSubmit() llama directo a submit(), sin comprobar
  // validity). Por eso aquí NO puede verificarse si fetch llega a invocarse o no: eso
  // depende del navegador y queda para una prueba E2E (p. ej. Playwright/Cypress en un
  // navegador real), no para esta prueba unitaria con jsdom. Lo que sí se puede y debe
  // verificar en este nivel es que el input queda marcado inválido por esas
  // restricciones nativas. No se etiqueta como defecto: las restricciones existen en el
  // componente, es una limitación del entorno de prueba, no del código bajo prueba.
  test.each([
    ['vacío', ''],
    ['sin arroba', 'sin-arroba'],
  ])('CP-FE-05 should_notSubmit_when_emailInvalidOrEmpty (correo %s)', (_case, email) => {
    render(<Login />);

    fillCredentials(email, 'Abcdef12');

    const emailInput = screen.getByPlaceholderText('ejemplo@correo.com');
    expect(emailInput).toBeRequired();
    expect(emailInput).toHaveAttribute('type', 'email');
    expect(emailInput.checkValidity()).toBe(false);
  });

  test('[DEFECTO] CP-FE-06 should_useHttpsEndpoint_forLogin', async () => {
    global.fetch.mockResolvedValue({ ok: true, json: async () => ({}) });
    render(<Login />);

    fillCredentials('ana@mail.com', 'Abcdef12');
    await clickSubmit();

    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1));
    const requestedUrl = global.fetch.mock.calls[0][0];
    expect(requestedUrl).toMatch(/^https:\/\//);
  });

  test('[DEFECTO] CP-FE-07 should_hideTechnicalErrorDetails', async () => {
    global.fetch.mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => ({ message: 'java.lang.NullPointerException at UserService.java:62' }),
    });
    render(<Login />);

    fillCredentials('ana@mail.com', 'Abcdef12');
    await clickSubmit();

    await waitForLoadingToFinish();
    expect(screen.queryByText(/NullPointerException/)).toBeNull();
  });
});
