const API_BASE = '/api';

async function jsonReq(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => res.statusText);
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  getConfig: () => jsonReq('/config'),
  getShelves: () => jsonReq('/shelves'),
  searchBooks: ({ q = '', audience = 'all', genre = 'all', live = false }) => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (audience && audience !== 'all') params.set('audience', audience);
    if (genre && genre !== 'all') params.set('genre', genre);
    if (live) params.set('live_search', 'true');
    return jsonReq(`/books?${params.toString()}`);
  },
  getAudiobook: (bookId) => jsonReq(`/books/${encodeURIComponent(bookId)}/audiobook`),
  getPageEstimate: (bookId, trimId) =>
    jsonReq(`/books/${encodeURIComponent(bookId)}/page_estimate?trim_id=${encodeURIComponent(trimId)}`),
  generateBookCover: (bookId) =>
    jsonReq(`/books/${encodeURIComponent(bookId)}/generate_cover`, { method: 'POST' }),
  calcSpine: (payload) =>
    jsonReq('/spine/calculate', { method: 'POST', body: JSON.stringify(payload) }),
  generatePrintBundle: (payload) =>
    jsonReq('/print/generate', { method: 'POST', body: JSON.stringify(payload) }),
  generateCover3D: (payload) =>
    jsonReq('/cover3d/generate', { method: 'POST', body: JSON.stringify(payload) }),
};
