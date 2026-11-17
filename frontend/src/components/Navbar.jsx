import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useWebSocket } from '../context/WebSocketContext';
import { useLanguage } from '../context/LanguageContext';
import { posLabel } from '../utils/posLabels';
import { tableDisplayName } from '../utils/tableDirectory';
import ThemePickerModal from './ThemePickerModal';
import { useNavigationOverlay } from '../hooks/useNavigationOverlay';
import {
  Palette,
  BellRing,
  LogOut,
  Languages,
} from 'lucide-react';

export const Navbar = ({
  tableInfo,
  onOpenCallWaiter,
  currentView,
  onNavigate,
  onReturnToLanding,
}) => {
  const { user, logout } = useAuth();
  const { connected } = useWebSocket();
  const { lang, setLang } = useLanguage();
  const label = text => posLabel(text, lang);
  const [themeModalOpen, setThemeModalOpen] = useState(false);
  const hasAdminNavigation = user?.role === 'admin' || user?.role === 'cashier';
  useNavigationOverlay('theme', themeModalOpen, setThemeModalOpen);

  return (
    <>
      <header className={`app-navbar ${user ? 'staff-navbar' : ''} ${hasAdminNavigation ? 'admin-navbar' : ''} sticky top-0 z-40 w-full backdrop-blur-xl bg-theme-surface/80 border-b border-theme-border/60 transition-colors`}>
        <div className={`max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4 ${hasAdminNavigation ? 'admin-navbar-content' : ''}`}>
          {/* Logo & Brand */}
          <div
            onClick={() => {
              if (tableInfo && onReturnToLanding) onReturnToLanding();
              else if (onNavigate) onNavigate('menu');
            }}
            className="flex items-center gap-2.5 sm:gap-3 cursor-pointer group min-w-0 shrink"
          >
            <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-full overflow-hidden flex items-center justify-center group-hover:scale-105 transition-transform shrink-0">
              <img src="/dunyo-logo.png" alt={label('Dunyo Choyxonasi logotipi')} className="w-full h-full object-contain" />
            </div>
            <div className="min-w-0">
              {/* Telefonda nom bitta qatorda qoladi — ilgari ikkiga bo'linib,
                  yuqori panel siqilib ketardi. */}
              <span className="app-navbar-brand block truncate font-extrabold text-sm sm:text-lg tracking-tight bg-gradient-to-r from-white via-white/95 to-amber-400 bg-clip-text text-transparent">
                {label('Dunyo Choyxonasi')}
              </span>
              {tableInfo ? (
                <div className="text-[11px] text-amber-400 font-bold flex items-center gap-1 whitespace-nowrap">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse shrink-0" />
                  {tableDisplayName(tableInfo, label)}
                  <span className="hidden sm:inline text-[9px] text-theme-muted font-normal underline ml-1">← {label('Boshqa stol')}</span>
                </div>
              ) : (
                <div className="text-[11px] text-theme-muted font-medium flex items-center gap-1">
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      connected ? 'bg-emerald-400' : 'bg-red-400'
                    }`}
                  />
                  {label(connected ? 'Tizim faol' : 'Aloqa...')}
                </div>
              )}
            </div>
          </div>

          {hasAdminNavigation && <div id="admin-primary-navigation-slot" className="admin-navbar-navigation" />}

          {/* Action Items */}
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <label className="app-navbar-languages inline-flex items-center gap-1 rounded-xl px-2 border border-theme-border/60 bg-black/20 text-theme-text">
              <Languages className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span className="sr-only">{label('Tilni tanlash')}</span>
              <select value={lang} onChange={event => setLang(event.target.value)}
                className="min-h-[44px] w-14 bg-transparent text-xs font-bold cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-theme-primary rounded">
                {[['uz', 'UZ'], ['oz', 'ЎЗ'], ['ru', 'RU'], ['en', 'EN']].map(([code, title]) =>
                  <option key={code} value={code} className="bg-theme-surface text-theme-text">{title}</option>)}
              </select>
            </label>

            {/* Theme switcher */}
            <button
              onClick={() => setThemeModalOpen(true)}
              title={label("Dizayn temasini o'zgartirish")}
              className={`${tableInfo ? 'hidden sm:block' : 'block'} p-2 rounded-xl border border-theme-border/60 hover:border-theme-primary/60 bg-white/5 hover:bg-white/10 transition-all text-theme-text`}
            >
              <Palette className="w-4 h-4 text-theme-primary" />
            </button>

            {/* Customer waiter call */}
            {tableInfo && !user && (
              <>
                <button
                  onClick={onOpenCallWaiter}
                  className="hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20 text-xs font-semibold transition-all"
                >
                  <BellRing className="w-3.5 h-3.5 animate-bounce-subtle" />
                  <span>{label('Ofitsiant chaqirish')}</span>
                </button>

              </>
            )}

            {/* Staff / Auth specific */}
            {user ? (
              <div className="flex items-center gap-2">
                <div className="hidden md:flex flex-col items-end">
                  <span className="text-xs font-semibold text-white">
                    {user.full_name ? label(user.full_name) : user.username}
                  </span>
                  <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-theme-primary/20 text-theme-primary font-bold">
                    {label(user.role)}
                  </span>
                </div>
                <button
                  onClick={logout}
                  title={label('Chiqish')}
                  className="p-2 rounded-xl border border-theme-border/60 hover:border-red-500/40 text-theme-muted hover:text-red-400 hover:bg-red-500/10 transition-all"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <ThemePickerModal
        isOpen={themeModalOpen}
        onClose={() => setThemeModalOpen(false)}
      />
    </>
  );
};

export default Navbar;
