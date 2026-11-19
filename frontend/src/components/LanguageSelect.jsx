import React from 'react';
import { Languages } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';

export default function LanguageSelect() {
  const { lang, setLang, ui } = useLanguage();
  return (
    <label className="app-navbar-languages inline-flex items-center gap-1 rounded-xl px-2 border border-theme-border/60 bg-black/20 text-theme-text">
      <Languages className="w-4 h-4 shrink-0" aria-hidden="true" />
      <span className="sr-only">{ui('Tilni tanlash')}</span>
      <select value={lang} onChange={event => setLang(event.target.value)}
        className="min-h-[44px] w-14 bg-transparent text-xs font-bold cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-theme-primary rounded">
        {[['uz', 'UZ'], ['oz', 'ЎЗ'], ['ru', 'RU'], ['en', 'EN']].map(([code, title]) =>
          <option key={code} value={code} className="bg-theme-surface text-theme-text">{title}</option>)}
      </select>
    </label>
  );
}
