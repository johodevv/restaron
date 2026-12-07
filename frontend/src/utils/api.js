import { connectionMonitor, reasonForStatus } from './connectionStatus.js';
import { serverClock } from './serverClock.js';

const rawApiUrl = import.meta.env?.VITE_API_URL || '';
export const BASE_URL = rawApiUrl
  ? (rawApiUrl.endsWith('/api/v1') ? rawApiUrl : `${rawApiUrl.replace(/\/+$/, '')}/api/v1`)
  : '/api/v1';

const transportMessages = {
  client_offline: 'Qurilma oflayn. Wi-Fi yoki mobil internetni tekshiring.',
  server_timeout: 'Server belgilangan vaqtda javob bermadi.',
  server_unreachable: 'Qurilma tarmoqqa ulangan, lekin serverga yetib bo‘lmadi.',
  mixed_connection: 'HTTPS sahifa HTTP serverga ulana olmaydi. Server manzilini tekshiring.',
  gateway_unreachable: 'Tashqi ulanish serverdan javob olmadi. Server yoki tunnel holatini tekshiring.',
  invalid_response: 'Server dastur kutgan shaklda javob bermadi.',
};

// What a proxy error in front of RestAron means for staff (see utils/connectionStatus.js).
const gatewayMessages = {
  server_offline: "Server kompyuteri bilan aloqa yo'q: kompyuter o'chiq yoki unda internet yo'q.",
  server_app_down: 'Server kompyuteri yoniq, lekin JavaPos dasturi javob bermayapti.',
  server_slow: 'Server juda sekin javob beryapti.',
};

function transportError(code, isRead, cause, text = null) {
  const message = text || transportMessages[code];
  const error = new Error(isRead ? message : message + ' Natija noma’lum. Qayta yuborishdan oldin hisobni tekshiring.', { cause });
  error.code = code;
  error.isTimeout = code === 'server_timeout';
  return error;
}

function fetchError(error, url, isRead) {
  if (globalThis.navigator?.onLine === false) return transportError('client_offline', isRead, error);
  if (error.isTimeout) return transportError('server_timeout', isRead, error);
  const mixed = globalThis.window?.location?.protocol === 'https:' && url.startsWith('http://');
  return transportError(mixed ? 'mixed_connection' : 'server_unreachable', isRead, error);
}

// Maydon nomlarini o'zbekchaga o'girish (xato xabarlari uchun)
const FIELD_LABELS = {
  username: 'Login',
  password: 'Parol',
  full_name: 'To\'liq ism',
  phone: 'Telefon',
  customer_phone: 'Mijoz telefoni',
  customer_name: 'Mijoz ismi',
  name: 'Nomi',
  price: 'Narxi',
  quantity: 'Soni',
  amount: 'Summa',
  payment_amount: "To'lov summasi",
  email: 'Email',
  number: 'Raqami',
  capacity: 'Sig\'imi',
};

// Pydantic xato turlarini tushunarli matnga aylantirish
function describeValidationError(item) {
  const field = Array.isArray(item.loc)
    ? item.loc.filter((x) => x !== 'body' && x !== 'query' && typeof x === 'string').pop()
    : null;
  const label = (field && FIELD_LABELS[field]) || field || 'Maydon';
  const ctx = item.ctx || {};

  switch (item.type) {
    case 'string_too_short':
      return `${label}: kamida ${ctx.min_length} ta belgi bo'lishi kerak`;
    case 'string_too_long':
      return `${label}: ko'pi bilan ${ctx.max_length} ta belgi bo'lishi mumkin`;
    case 'missing':
      return `${label}: to'ldirilishi shart`;
    case 'greater_than':
      return `${label}: ${ctx.gt} dan katta bo'lishi kerak`;
    case 'greater_than_equal':
      return `${label}: kamida ${ctx.ge} bo'lishi kerak`;
    case 'less_than_equal':
      return `${label}: ko'pi bilan ${ctx.le} bo'lishi mumkin`;
    case 'int_parsing':
    case 'float_parsing':
      return `${label}: raqam kiritilishi kerak`;
    case 'value_error':
      return `${label}: ${item.msg || "noto'g'ri qiymat"}`;
    default:
      return `${label}: ${item.msg || "noto'g'ri qiymat"}`;
  }
}

/**
 * FastAPI xato javobini O'QILADIGAN matnga aylantiradi.
 *
 * Muhim: tekshiruv (422) xatolarida `detail` MASSIV bo'ladi. Ilgari u
 * to'g'ridan-to'g'ri `new Error()` ga berilardi va foydalanuvchi
 * "[object Object]" degan ma'nosiz xabar ko'rardi — shuning uchun
 * formalar "ishlamayapti" bo'lib tuyulardi.
 */
export function formatApiError(errorData) {
  if (!errorData) return null;
  const detail = errorData.detail ?? errorData.message;
  if (!detail) return null;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((d) => (typeof d === 'string' ? d : describeValidationError(d)))
      .filter(Boolean);
    return msgs.length ? msgs.join('\n') : null;
  }
  if (typeof detail === 'object') return detail.msg || detail.message || JSON.stringify(detail);
  return String(detail);
}

async function executeFetch(url, config, timeoutMs) {
  config.signal?.throwIfAborted();
  const controller = new AbortController();
  const forwardAbort = () => controller.abort();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  if (config.signal) {
    if (config.signal.aborted) {
      controller.abort();
    } else {
      config.signal.addEventListener('abort', forwardAbort, { once: true });
    }
  }

  try {
    const sent = performance.now();
    const response = await fetch(url, { ...config, signal: controller.signal });
    if (response.ok) serverClock.sync(response.headers, sent);
    // fetch resolves at headers. Keep the deadline until the body is received,
    // and let the same safe retry path handle a connection lost during it.
    const text = await response.text();
    return { ok: response.ok, status: response.status, headers: response.headers,
      json: async () => JSON.parse(text), text: async () => text };
  } catch (err) {
    if (config.signal?.aborted) throw config.signal.reason;
    if (timedOut) throw Object.assign(new Error('Request timed out', { cause: err }), { isTimeout: true });
    throw err;
  } finally {
    clearTimeout(timer);
    config.signal?.removeEventListener('abort', forwardAbort);
  }
}

async function request(endpoint, options = {}) {
  const token = localStorage.getItem('restaron_token');
  const method = (options.method || 'GET').toUpperCase();
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  };

  const isIdempotent = Boolean(
    options.idempotent ||
    (method === 'POST' && (
      endpoint.includes('/waiter-create') ||
      endpoint.includes('/add-items') ||
      endpoint.includes('/send-to-kitchen') ||
      endpoint.includes('/checkout') || endpoint === '/orders/' || endpoint === '/debts/'
    )) || (method === 'PATCH' && (endpoint.endsWith('/delta') || /^\/debts\/\d+\/pay$/.test(endpoint))) ||
    (method === 'POST' && (/^\/orders\/\d+\/print-bill$/.test(endpoint) ||
      /^\/receipts\/print-jobs\/\d+\/reprint$/.test(endpoint) ||
      /^\/receipts\/\d+\/print-usb(?:\?|$)/.test(endpoint) || endpoint === '/receipts/print-raw-usb'))
  );

  // A new login changes jti/iat, but an unresolved operation still belongs to
  // the same user. This value only namespaces retries; the server authenticates.
  let operationUser = 'guest';
  try {
    const payload = token?.split('.')[1];
    if (payload) operationUser = String(JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/'))).sub);
  } catch (_) {}
  const operationIdentity = JSON.stringify([BASE_URL, operationUser, method, endpoint, options.body || null]);
  let pendingOperations = {};
  try { pendingOperations = JSON.parse(sessionStorage.getItem('restaron_pending_operations') || '{}'); } catch (_) {}
  const saveOperation = (key) => {
    try {
      const latest = JSON.parse(sessionStorage.getItem('restaron_pending_operations') || '{}');
      if (key) latest[operationIdentity] = key; else delete latest[operationIdentity];
      sessionStorage.setItem('restaron_pending_operations', JSON.stringify(latest));
    } catch (_) {}
  };
  if (isIdempotent && !headers['Idempotency-Key']) {
    headers['Idempotency-Key'] =
      pendingOperations[operationIdentity] || (typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `idemp_${Date.now()}_${Math.random().toString(36).substring(2, 11)}`);
  }
  if (isIdempotent) saveOperation(headers['Idempotency-Key']);

  const config = {
    ...options,
    headers,
  };

  if (options.body && typeof options.body === 'object' && !(options.body instanceof FormData)) {
    config.body = JSON.stringify(options.body);
  }

  const url = endpoint.startsWith('http') ? endpoint : `${BASE_URL}${endpoint}`;
  const isGet = method === 'GET';
  // Peak-load measurements can exceed 25s on a busy SQLite host. This is a
  // recovery window, not a performance claim: retry keeps the same saved key.
  const timeoutMs = options.timeoutMs ?? (isGet ? 15000 : (isIdempotent ? 60000 : 25000));

  let response;
  try {
    response = await executeFetch(url, config, timeoutMs);
  } catch (netErr) {
    if (config.signal?.aborted) throw config.signal.reason;
    const failure = fetchError(netErr, url, isGet);
    if (failure.code === 'client_offline') connectionMonitor.noteFailure('device_offline');
    else void connectionMonitor.requestCheck();
    if (['client_offline', 'mixed_connection'].includes(failure.code) ||
        (!isIdempotent && (netErr.isTimeout || !isGet))) throw failure;

    // FAQAT GET uchun 2 marta qayta urinish
    let lastErr = netErr;
    response = null;
    for (const delay of [800, 3000]) {
      try {
        await new Promise((r) => setTimeout(r, delay));
        if (config.signal?.aborted) throw config.signal.reason;
        response = await executeFetch(url, config, timeoutMs);
        break;
      } catch (retryErr) {
        lastErr = retryErr;
        if (config.signal?.aborted) throw config.signal.reason;
        if (retryErr.isTimeout || globalThis.navigator?.onLine === false) throw fetchError(retryErr, url, isGet);
      }
    }
    if (!response) {
      throw fetchError(lastErr, url, isGet);
    }
  }

  // Any reply from RestAron itself is contact; a proxy error page says why it is missing.
  const linkReason = reasonForStatus(response.status, response.headers.get('content-type'));
  if (linkReason) connectionMonitor.noteFailure(linkReason);
  else connectionMonitor.noteContact();

  // SPA fallback (masalan Vercel) API so'roviga HTML qaytarsa, quyidagi
  // response.json() tushunarsiz "Unexpected token '<'" xatosini beradi.
  // Shuning uchun buni alohida, aniq xabar bilan ushlaymiz.
  const contentType = response.headers.get('content-type') || '';
  if (response.ok && contentType.includes('text/html')) {
    throw transportError('invalid_response', isGet);
  }

  if (!response.ok) {
    if (isIdempotent && response.status < 500) saveOperation(null);
    // 401 javobida (login so'rovidan tashqari) tokenni o'chir va restaron:unauthorized hodisasi yubor
    const isLogin = endpoint.includes('/auth/login') || endpoint.endsWith('/login');
    if (response.status === 401 && !isLogin && localStorage.getItem('restaron_token') === token) {
      localStorage.removeItem('restaron_token');
      window.dispatchEvent(new Event('restaron:unauthorized'));
    }

    let errorDetail;
    let errorData = null;
    try {
      errorData = await response.json();
      errorDetail = formatApiError(errorData);
    } catch (e) { /* An intermediary can return a non-JSON error page. */ }
    const status = response.status;
    const gateway = !errorDetail && (status === 502 || status === 504 || (status >= 520 && status <= 530 && response.headers.has('cf-ray')));
    const defaults = {
      401: "Sessiya tugadi. Qaytadan kiring.",
      403: "Bu amal uchun ruxsatingiz yo'q.",
      404: "Ma'lumot topilmadi.",
      429: 'So‘rovlar juda ko‘p. Biroz kutib, qayta urining.',
      503: 'Server xizmati vaqtincha ishlamayapti.',
    };
    const err = gateway ? transportError('gateway_unreachable', isGet, undefined, gatewayMessages[linkReason]) : new Error(
      errorDetail || defaults[status] || (status >= 500 ? `Serverda ichki xato (${status}).` : `So‘rov bajarilmadi (${status}).`)
    );
    err.status = response.status;
    if (gateway && linkReason) err.reason = linkReason;
    if (errorData) {
      err.response = { status: response.status, data: errorData };
    } else {
      err.response = { status: response.status };
    }
    throw err;
  }

  if (response.status === 204) {
    if (isIdempotent) saveOperation(null);
    return null;
  }

  let result;
  try {
    result = options.responseType === 'text' ? await response.text() : await response.json();
  } catch (error) {
    throw transportError('invalid_response', isGet, error);
  }
  if (isIdempotent) saveOperation(null);
  return result;
}

export const api = {
  get: (endpoint, options = {}) => request(endpoint, { ...options, method: 'GET' }),
  getText: (endpoint, options = {}) => request(endpoint, { ...options, method: 'GET', responseType: 'text' }),
  post: (endpoint, body, options = {}) => request(endpoint, { ...options, method: 'POST', body }),
  patch: (endpoint, body, options = {}) => request(endpoint, { ...options, method: 'PATCH', body }),
  put: (endpoint, body, options = {}) => request(endpoint, { ...options, method: 'PUT', body }),
  delete: (endpoint, options = {}) => request(endpoint, { ...options, method: 'DELETE' }),
};

export default api;
