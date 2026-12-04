/** Printer states reported by the server (see docs/ALIPOS_REJA.md, O1). Texts are interface label keys. */
export const PRINTER_STATES = {
  ok: ['Hammasi joyida', 'good'],
  paper_near_end: ['Qog‘oz tugayapti', 'warn'],
  paper_out: ['Qog‘oz tugagan', 'bad'],
  cover_open: ['Qopqoq ochiq', 'bad'],
  cutter_error: ['Chek kesgich xatosi', 'bad'],
  overheat: ['Printer qizib ketdi, kuting', 'warn'],
  printer_error: ['Printer xatosi, o‘chirib yoqing', 'bad'],
  not_ready: ['Printer tayyor emas', 'bad'],
  offline: ['Printer bilan aloqa yo‘q', 'bad'],
  no_status: ['Printer holatini aytmaydi', 'idle'],
  unknown: ['Hali tekshirilmagan', 'idle'],
  driver: ['Windows drayveri orqali', 'idle'],
};

export const describeState = state => {
  const [text, tone] = PRINTER_STATES[state] || PRINTER_STATES.unknown;
  return { text, tone };
};

/** Apply one printer's new status to every slot that uses it (the bar may share the till printer). */
export function applyPrinterStatus(rows, printer, status) {
  if (!printer || !status) return rows;
  return rows.map(row => row.printer === printer
    ? { ...row, ...status, slot: row.slot, label: row.label, printer: row.printer }
    : row);
}

/** Printers that cannot print right now, one entry per physical printer. */
export function blockingPrinters(rows) {
  const seen = new Set();
  return rows.filter(row => {
    if (!row.printer || !row.blocking || seen.has(row.printer)) return false;
    seen.add(row.printer);
    return true;
  });
}

export const TRANSPORT_NAMES = { usb: 'USB (Windows)', lan: 'LAN' };

/** Same rule as the server: an IPv4 address (with or without a port) is LAN, any other name is a Windows printer. */
export function transportOf(value) {
  const text = (value || '').trim();
  if (!text) return null;
  const parts = text.split(':')[0].split('.');
  return parts.length === 4 && parts.every(part => /^\d+$/.test(part) && Number(part) <= 255) ? 'lan' : 'usb';
}

/** This restaurant's wiring: the till printer on USB, the kitchen printers on the network. */
export function connectionWarning(slot, value) {
  const transport = transportOf(value);
  if (slot === 'customer' && transport === 'lan') {
    return 'Kassa printeri USB orqali ulanishi kerak: IP o‘rniga Windows printer nomini yozing.';
  }
  if ((slot === 'kitchen1' || slot === 'kitchen2') && transport === 'usb') {
    return 'Oshxona printeri LAN orqali ulanishi kerak: printerning IP manzilini yozing.';
  }
  return null;
}

export function checkedTime(value) {
  const date = value ? new Date(value) : null;
  if (!date || Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('ru-RU', {
    timeZone: 'Asia/Tashkent', hour: '2-digit', minute: '2-digit', second: '2-digit',
  }).format(date);
}
