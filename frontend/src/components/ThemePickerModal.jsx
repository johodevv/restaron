import { useUiLabel } from '../context/LanguageContext';
import React from 'react';
import { useTheme } from '../context/ThemeContext';
import { X, Check } from 'lucide-react';
import { useDialogFocus } from '../hooks/useDialogFocus';
import { STAFF_COLORS } from '../utils/brand';

export const ThemePickerModal = ({ isOpen, onClose }) => {
  const ui = useUiLabel();
  const { currentTheme, setTheme, activeThemes, allThemes, staffSide, staffColor, setStaffColor } = useTheme();
  const dialogRef = useDialogFocus(isOpen, onClose);

  if (!isOpen) return null;

  // Foydalanuvchi faqat admin ruxsat bergan 2 ta temadan yoki barchasidan tanlay oladi
  const guestThemes = allThemes.filter((t) => activeThemes.includes(t.slug));
  // Xodimlar — 3 ta JavaPos rangi (shu qurilma uchun); mijoz — restoran temalari
  const options = staffSide
    ? STAFF_COLORS.map((color) => ({ slug: color.slug, name: color.name, bg: color.swatch, primary: color.swatch }))
    : (guestThemes.length ? guestThemes : allThemes);
  const selected = staffSide ? staffColor : currentTheme;
  const choose = staffSide ? setStaffColor : setTheme;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-fade-in">
      <div ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="theme-picker-title" className="w-full max-w-md p-6 rounded-2xl glass-card border border-theme-border bg-theme-surface shadow-2xl text-theme-text">
        <div className="flex items-center justify-between mb-4">
          <h3 id="theme-picker-title" className="text-lg font-bold">{ui(staffSide ? 'Dastur rangi' : '🎨 Dizayn Temasini Tanlash')}</h3>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-white/10 text-theme-muted hover:text-white transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-xs text-theme-muted mb-4">
          {ui(staffSide ? 'Tanlangan rang shu qurilmada saqlanadi.' : "Restoran tomonidan tavsiya etilgan dizayn ko'rinishini tanlang:")}
        </p>

        <div className="grid grid-cols-1 gap-3">
          {options.map((t) => {
            const isSelected = selected === t.slug;
            return (
              <button
                key={t.slug}
                aria-pressed={isSelected}
                onClick={() => {
                  choose(t.slug);
                  onClose();
                }}
                className={`flex items-center justify-between p-3.5 rounded-xl border transition-all ${
                  isSelected
                    ? 'border-theme-primary bg-theme-primary/10 shadow-glow'
                    : 'border-theme-border hover:border-theme-primary/50 hover:bg-white/5'
                }`}
              >
                <div className="flex items-center gap-3">
                  <div
                    className="w-7 h-7 rounded-full flex items-center justify-center text-sm shadow-inner"
                    style={{ backgroundColor: t.bg, border: `2px solid ${t.primary}` }}
                  >
                    {t.icon}
                  </div>
                  <div className="text-left">
                    <div className="text-sm font-semibold">{ui(t.name)}</div>
                    {!staffSide && <div className="text-[11px] text-theme-muted">
                      {ui("Asosiy rang:")} <span style={{ color: t.primary }}>{t.primary}</span>
                    </div>}
                  </div>
                </div>

                {isSelected && (
                  <div className="w-6 h-6 rounded-full bg-theme-primary flex items-center justify-center text-white">
                    <Check className="w-4 h-4" />
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};

export default ThemePickerModal;
