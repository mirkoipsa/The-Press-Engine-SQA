import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import NewsFeed from './NewsFeed';

/**
 * Suite de seguridad del Grupo 13 (SQA) para el componente NewsFeed.
 * Cubre el caso CP-FE-50 de casos/casos.csv.
 */
describe('NewsFeed - Seguridad (CP-FE-50)', () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  test('CP-FE-50 should_showOnlyApprovedAdsWithImage', async () => {
    const ads = [
      { id: 'ad1', status: 'PENDING', imageUrl: 'http://x/1.png', brand: 'A', durationDays: 7 },
      { id: 'ad2', status: 'REJECTED', imageUrl: 'http://x/2.png', brand: 'B', durationDays: 7 },
      { id: 'ad3', status: 'APPROVED', imageUrl: '', brand: 'C', durationDays: 7 },
      { id: 'ad4', status: 'APPROVED', imageUrl: 'http://x/4.png', brand: 'D', durationDays: 7 },
    ];
    global.fetch = jest.fn((url) => {
      if (url.includes('/api/posts/publicadas')) {
        return Promise.resolve({ ok: true, json: async () => [] });
      }
      if (url.includes('/api/advertisements')) {
        return Promise.resolve({ ok: true, json: async () => ads });
      }
      return Promise.resolve({ ok: true, json: async () => [] });
    });

    const { container } = render(<NewsFeed user={null} />);

    await waitFor(() => expect(screen.queryByText('Cargando noticias...')).not.toBeInTheDocument());

    expect(container.querySelectorAll('.ad-card img')).toHaveLength(1);
  });
});
