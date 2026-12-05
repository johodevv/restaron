/**
 * B1: staff screens carry the program's JavaPos brand; everything a guest sees stays
 * Dunyo Choyxonasi. The page head (tab icon, title, phone app) follows who is looking.
 */
export const STAFF_BRAND = {
  name: 'JavaPos',
  tagline: 'system of automation',
  mark: '/javapos-mark.png',
};

// Interface label key of the guests' page title.
export const GUEST_TITLE = 'Dunyo Choyxonasi — Rasmiy Menyu';

// Only staff install the phone app, so guests get no manifest.
export const STAFF_HEAD = {
  icon: '/javapos-favicon.png', iconType: 'image/png',
  touchIcon: '/javapos-apple-touch-icon.png', appTitle: 'JavaPos', manifest: '/manifest.webmanifest',
};
export const GUEST_HEAD = {
  icon: '/dunyo-logo-128.webp', iconType: 'image/webp',
  touchIcon: '/apple-touch-icon.png', appTitle: 'Dunyo', manifest: null,
};

/** Staff: signed in, on the sign-in page, or still restoring a saved session. */
export const isStaffSide = ({ user, view, authLoading, hasSession }) =>
  Boolean(user) || view === 'login' || Boolean(authLoading && hasSession);

export function applyBrand(doc, staff, guestTitle) {
  const head = staff ? STAFF_HEAD : GUEST_HEAD;
  const set = (selector, attributes) => {
    const element = doc.head.querySelector(selector);
    if (element) Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, value));
  };
  set('link[rel="icon"]', { href: head.icon, type: head.iconType });
  set('link[rel="apple-touch-icon"]', { href: head.touchIcon });
  set('meta[name="apple-mobile-web-app-title"]', { content: head.appTitle });

  let manifest = doc.head.querySelector('link[rel="manifest"]');
  if (!head.manifest) manifest?.remove();
  else {
    if (!manifest) {
      manifest = doc.createElement('link');
      manifest.setAttribute('rel', 'manifest');
      doc.head.appendChild(manifest);
    }
    manifest.setAttribute('href', head.manifest);
  }
  doc.title = staff ? STAFF_BRAND.name : guestTitle;
}

/** B2: the three JavaPos colours staff choose from. Their palettes are in index.css. */
export const STAFF_COLORS = [
  { slug: 'violet', name: 'Binafsha', swatch: '#7f22e0' },
  { slug: 'green', name: 'Yashil', swatch: '#16875f' },
  { slug: 'blue', name: 'Ko‘k', swatch: '#2f74dd' },
];
export const STAFF_COLOR_KEY = 'restaron_staff_color';
export const normalizeStaffColor = value => (STAFF_COLORS.some(color => color.slug === value) ? value : 'violet');

/** Staff screens use the JavaPos palette of the chosen colour; guests keep their own theme. */
export function applyTheme(root, { staff, color, guestTheme }) {
  root.setAttribute('data-theme', staff ? 'javapos' : guestTheme);
  if (staff) root.setAttribute('data-accent', normalizeStaffColor(color));
  else root.removeAttribute('data-accent');
}
