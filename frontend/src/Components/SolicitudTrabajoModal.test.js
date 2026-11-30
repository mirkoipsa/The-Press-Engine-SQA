import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import SolicitudTrabajoModal from './SolicitudTrabajoModal';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente SolicitudTrabajoModal.
 * Cubre los casos CP-FE-28, 29 y 30 de casos/casos.csv.
 */
describe('SolicitudTrabajoModal - Seguridad (CP-FE-28 a CP-FE-30)', () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  const user = { id: 'u1', name: 'Ana', email: 'ana@mail.com' };

  function submitButton() {
    return screen.getByRole('button', { name: /Enviar Solicitud/i });
  }

  test.each([
    ['9 caracteres (rechazado)', 'a'.repeat(9), false],
    ['10 caracteres (aceptado)', 'a'.repeat(10), true],
  ])('CP-FE-28 should_enforceMinReasonLength10 (%s)', async (_case, motivo, shouldSubmit) => {
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    const onSubmit = jest.fn().mockResolvedValue(undefined);
    const onClose = jest.fn();
    render(<SolicitudTrabajoModal isOpen onClose={onClose} onSubmit={onSubmit} user={user} />);

    userEvent.type(screen.getByLabelText(/Motivo/), motivo);
    userEvent.click(submitButton());

    if (shouldSubmit) {
      await waitFor(() => expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ motivo })));
    } else {
      expect(alertSpy).toHaveBeenCalledWith('Por favor, escribe un motivo de al menos 10 caracteres');
      expect(onSubmit).not.toHaveBeenCalled();
    }
  });

  test('CP-FE-29 should_blockSolicitud_when_noUser', () => {
    const alertSpy = jest.spyOn(window, 'alert').mockImplementation(() => {});
    const onSubmit = jest.fn();
    render(<SolicitudTrabajoModal isOpen onClose={jest.fn()} onSubmit={onSubmit} user={null} />);

    userEvent.type(screen.getByLabelText(/Motivo/), 'Un motivo suficientemente largo');
    userEvent.click(submitButton());

    expect(alertSpy).toHaveBeenCalledWith('Error: Información de usuario no disponible');
    expect(onSubmit).not.toHaveBeenCalled();
  });

  test('CP-FE-30 should_limitReasonTo500Chars', () => {
    render(<SolicitudTrabajoModal isOpen onClose={jest.fn()} onSubmit={jest.fn()} user={user} />);

    expect(screen.getByLabelText(/Motivo/)).toHaveAttribute('maxLength', '500');
  });
});
