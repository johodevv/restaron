import React, { createContext, useContext, useState, useEffect } from 'react';
import { applyTheme, normalizeStaffColor, STAFF_COLOR_KEY } from '../utils/brand';
import { staffMode } from '../pages/waiter/alipos/aliposMode';

export const ALL_THEMES = [
  { id: 1, slug: 'elegant-dark', name: 'Elegant Dark', icon: '✨', primary: '#D4AF37', bg: '#0b0b14' },
  { id: 2, slug: 'fresh-green', name: 'Fresh Green', icon: '🌿', primary: '#10b981', bg: '#061812' },
  { id: 3, slug: 'warm-sunset', name: 'Warm Sunset', icon: '🌅', primary: '#f97316', bg: '#160c07' },
  { id: 4, slug: 'ocean-blue', name: 'Ocean Blue', icon: '🌊', primary: '#0ea5e9', bg: '#061322' },
  { id: 5, slug: 'royal-purple', name: 'Royal Purple', icon: '👑', primary: '#a855f7', bg: '#12091c' },
  { id: 6, slug: 'minimalist-white', name: 'Minimalist White', icon: '⚪', primary: '#2563eb', bg: '#f8fafc' },
];

const ThemeContext = createContext(null);

export const ThemeProvider = ({ children }) => {
  const [currentTheme, setCurrentTheme] = useState(
    localStorage.getItem('restaron_theme') || 'elegant-dark'
  );
  // Admin tomonidan tanlangan 2 ta tema (default: elegant-dark va fresh-green)
  const [activeThemes, setActiveThemes] = useState([
    'elegant-dark',
    'fresh-green'
  ]);

  // B2: staff screens follow the JavaPos colour chosen on this device; the guest theme is kept apart.
  const [staffSide, setStaffSide] = useState(false);
  const [staffColor, setStaffColor] = useState(() => normalizeStaffColor(localStorage.getItem(STAFF_COLOR_KEY)));

  useEffect(() => {
    applyTheme(document.documentElement, { staff: staffSide, color: staffColor, guestTheme: currentTheme });
    staffMode(); // <html data-staff-mode>: the older staff screens are light or dark with the AliPos ones
    localStorage.setItem('restaron_theme', currentTheme);
    localStorage.setItem(STAFF_COLOR_KEY, staffColor);
  }, [currentTheme, staffSide, staffColor]);

  const setTheme = (slug) => {
    setCurrentTheme(slug);
  };

  const toggleBetweenActive = () => {
    const next = currentTheme === activeThemes[0] ? activeThemes[1] : activeThemes[0];
    setTheme(next);
  };

  return (
    <ThemeContext.Provider
      value={{
        currentTheme,
        setTheme,
        activeThemes,
        setActiveThemes,
        toggleBetweenActive,
        allThemes: ALL_THEMES,
        staffSide,
        setStaffSide,
        staffColor,
        setStaffColor,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = () => useContext(ThemeContext);
