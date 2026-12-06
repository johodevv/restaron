import React, { useState } from 'react';
import { FileSpreadsheet, LogOut, Moon, Palette, RefreshCw, Settings, ShoppingCart, Sun } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { useNavigationOverlay } from '../hooks/useNavigationOverlay';
import { posLabel } from '../utils/posLabels';
import { AliposRoot, ConnectionButton } from '../pages/waiter/alipos/AliposFrame';
import { useAliposMode } from '../pages/waiter/alipos/aliposMode';
import AdminProfileButton from './AdminProfileButton';
import { isManagementTab, isReportTab, sectionAllowed } from './AdminNavigation';
import JavaPosMark from './JavaPosMark';
import ThemePickerModal from './ThemePickerModal';

/** Where the till puts its own buttons (Stollar, С собой, Доставка, Smena, Chaqiruvlar) while it is open. */
export const STAFF_RAIL_SLOT = 'staff-rail-slot';

const LANGUAGES = [['uz', 'UZ'], ['oz', 'ЎЗ'], ['ru', 'RU'], ['en', 'EN']];

/**
 * The admin and cashier left rail, in place of the old top bar: the JavaPos mark, the three sections (Stollar va QR is inside Boshqaruv), the till's own
 * buttons under them, and at the bottom language, colour, light/dark, refresh, the profile and «Chiqish».
 */
export default function StaffRail({ tab, onNavigate, role, onRefresh }) {
  const { user, logout } = useAuth();
  const { lang, setLang } = useLanguage();
  const label = text => posLabel(text, lang);
  const [mode, toggleMode] = useAliposMode();
  const [colours, setColours] = useState(false);
  useNavigationOverlay('theme', colours, setColours);
  const initials = (user?.full_name || user?.username || '?').trim().split(/\s+/).map(part => part[0]).slice(0, 2).join('').toUpperCase();

  const section = (key, Icon, text, active, go) => <button type="button" className="till-tab staff-rail-section" data-tab={key}
    id={`admin-primary-${key}`} aria-current={active ? 'page' : undefined} onClick={go}>
    <Icon size={20} aria-hidden="true" /><span>{text}</span>
  </button>;

  return <>
    <AliposRoot mode={mode} className="staff-rail" data-testid="staff-rail">
      <div className="staff-rail-mark" title="JavaPos"><JavaPosMark className="w-10 h-10 rounded-xl" /></div>
      <nav className="staff-rail-sections" aria-label={label('Asosiy boshqaruv')}>
        {section('pos', ShoppingCart, label('Buyurtma olish'), tab === 'pos', () => onNavigate('pos'))}
        {sectionAllowed(role, 'payments') && section('payments', FileSpreadsheet, label('Hisobotlar'), isReportTab(tab),
          () => onNavigate(sectionAllowed(role, 'overview') ? 'overview' : 'payments'))}
        {role !== 'cashier' && section('menu', Settings, label('Boshqaruv'), isManagementTab(tab), () => onNavigate('menu'))}
      </nav>
      <div id={STAFF_RAIL_SLOT} className="staff-rail-slot" />
      <span className="till-space" />
      <div className="staff-rail-tools">
        <ConnectionButton ui={label} />
        {onRefresh && <button type="button" className="ap-ib" aria-label={label('Ma’lumotlarni yangilash')} title={label('Yangilash')} onClick={onRefresh}>
          <RefreshCw size={19} aria-hidden="true" /></button>}
        <button type="button" className="ap-ib" aria-pressed={mode === 'dark'} aria-label={label('Tungi rejim')} title={label('Tungi rejim')} onClick={toggleMode}>
          {mode === 'dark' ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}</button>
        <button type="button" className="ap-ib" aria-label={label("Dizayn temasini o'zgartirish")} title={label("Dizayn temasini o'zgartirish")} onClick={() => setColours(true)}>
          <Palette size={19} aria-hidden="true" /></button>
        <label className="staff-rail-lang" title={label('Tilni tanlash')}>
          <span className="sr-only">{label('Tilni tanlash')}</span>
          <select value={lang} onChange={event => setLang(event.target.value)}>
            {LANGUAGES.map(([code, title]) => <option key={code} value={code}>{title}</option>)}
          </select>
        </label>
        <button type="button" className="ap-ib staff-rail-out" aria-label={label('Chiqish')} title={label('Chiqish')} onClick={logout}>
          <LogOut size={19} aria-hidden="true" /></button>
      </div>
      <AdminProfileButton className="staff-rail-me">
        <span className="ap-avatar" aria-hidden="true">{initials}</span>
        <span className="staff-rail-name">{user?.full_name ? label(user.full_name) : user?.username}</span>
      </AdminProfileButton>
    </AliposRoot>
    <ThemePickerModal isOpen={colours} onClose={() => setColours(false)} />
  </>;
}
