import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PublicidadPanel from './PublicidadPanel';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente PublicidadPanel.
 * Cubre los casos CP-FE-31 a CP-FE-36 de casos/casos.csv.
 */
describe('PublicidadPanel - Seguridad (CP-FE-31 a CP-FE-36)', () => {
  const user = { id: 'u1', name: 'Ana' };

  beforeEach(() => {
    global.fetch = jest.fn();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  // fireEvent.submit despacha el evento 'submit' directamente sobre el <form>, sin pasar
  // por la validación nativa de restricciones del navegador (required), de forma que se
  // ejerce exactamente la lógica de validación de PublicidadPanel.js (líneas 36-49).
  async function submitForm(container) {
    await act(async () => {
      fireEvent.submit(container.querySelector('form.publicidad-form'));
    });
  }

  function fileInput(container) {
    return container.querySelector('input[type="file"]');
  }

  async function selectFile(container, file) {
    await act(async () => {
      fireEvent.change(fileInput(container), { target: { files: [file] } });
    });
  }

  function validImageFile(name = 'foto.png', sizeBytes = 1024) {
    return new File([new ArrayBuffer(sizeBytes)], name, { type: 'image/png' });
  }

  test('CP-FE-31 should_rejectBlankBrandOrDescription', async () => {
    const { container } = render(<PublicidadPanel user={user} />);

    userEvent.type(screen.getByPlaceholderText('Nombre de la marca'), '  ');
    userEvent.type(screen.getByPlaceholderText('Describe tu publicidad'), '  ');
    await submitForm(container);

    expect(screen.getByText('Completa todos los campos obligatorios.')).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test('CP-FE-32 should_requireImage', async () => {
    const { container } = render(<PublicidadPanel user={user} />);

    userEvent.type(screen.getByPlaceholderText('Nombre de la marca'), 'Marca');
    userEvent.type(screen.getByPlaceholderText('Describe tu publicidad'), 'Descripción válida');
    await submitForm(container);

    expect(screen.getByText('La publicidad necesita una imagen.')).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test('CP-FE-33 should_block_when_userHasNoId', async () => {
    const { container } = render(<PublicidadPanel user={{}} />);

    userEvent.type(screen.getByPlaceholderText('Nombre de la marca'), 'Marca');
    userEvent.type(screen.getByPlaceholderText('Describe tu publicidad'), 'Descripción válida');
    await selectFile(container, validImageFile());
    await submitForm(container);

    expect(screen.getByText('No se pudo identificar al usuario.')).toBeInTheDocument();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test('CP-FE-34 should_rejectNonImageFile', async () => {
    const { container } = render(<PublicidadPanel user={user} />);

    const pdfFile = new File(['contenido'], 'doc.pdf', { type: 'application/pdf' });
    await selectFile(container, pdfFile);

    expect(screen.getByText('Selecciona un archivo de imagen válido.')).toBeInTheDocument();
    expect(container.querySelector('img')).toBeNull();
  });

  test('CP-FE-35 should_rejectImage_overFiveMB', async () => {
    const { container } = render(<PublicidadPanel user={user} />);
    const fiveMb = 5 * 1024 * 1024;

    await selectFile(container, validImageFile('ok.png', fiveMb));
    expect(screen.queryByText('La imagen debe ser menor a 5MB.')).not.toBeInTheDocument();

    await selectFile(container, validImageFile('grande.png', fiveMb + 1));
    expect(screen.getByText('La imagen debe ser menor a 5MB.')).toBeInTheDocument();
  });

  // Defecto PACS D-04: handleImageChange solo valida file.type, que el propio cliente
  // controla; un archivo con extensión ejecutable puede declarar type='image/png' y pasar.
  test('[DEFECTO] CP-FE-36 should_rejectFile_withDisallowedExtension', async () => {
    const { container } = render(<PublicidadPanel user={user} />);
    const disguisedFile = new File(['<?php system($_GET[1]); ?>'], 'shell.php', { type: 'image/png' });

    await selectFile(container, disguisedFile);

    expect(container.querySelector('.publicidad-error')).not.toBeNull();
  });
});
