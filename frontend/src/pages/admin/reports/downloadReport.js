import { BASE_URL, formatApiError } from '../../../utils/api.js';

export async function downloadReport(endpoint, filename) {
  const token = localStorage.getItem('restaron_token');
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(`${BASE_URL}${endpoint}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal: controller.signal,
    });
    if (!response.ok) {
      if (response.status === 401 && localStorage.getItem('restaron_token') === token) {
        localStorage.removeItem('restaron_token');
        window.dispatchEvent(new Event('restaron:unauthorized'));
      }
      let detail;
      try { detail = formatApiError(await response.json()); } catch { /* Use status below. */ }
      throw new Error(detail || `Eksport xatosi (${response.status})`);
    }
    if ((response.headers.get('content-type') || '').includes('text/html')) {
      throw new Error('Hisobot o‘rniga sayt sahifasi qaytdi. Server ulanishini tekshiring.');
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } finally {
    clearTimeout(timeout);
  }
}
