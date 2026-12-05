import React from 'react';
import { Image as ImageIcon, Languages, List, LogOut, Moon, Palette, Server, UserRound, Volume2 } from 'lucide-react';
import AdminProfileButton from '../../../components/AdminProfileButton';
import { useAuth } from '../../../context/AuthContext';
import { useLanguage } from '../../../context/LanguageContext';
import { useTheme } from '../../../context/ThemeContext';
import { useConnectionStatus } from '../../../hooks/useConnectionStatus';
import { STAFF_BRAND, STAFF_COLORS } from '../../../utils/brand';
import { ConnectionButton, useNow } from './AliposFrame';
import { LANGUAGES } from './aliposMode';
import { money, shiftSummary } from './tableModel';

/** «Смена»: what is open on me, this device's settings and «Выйти». */
export default function ShiftScreen({ pos, mode, onToggleMode, asList, onToggleList, photos, onTogglePhotos }) {
  const { label, mutationStatus, setSoundEnabled, soundEnabled, tables, ui, user } = pos;
  const { logout } = useAuth();
  const { lang, setLang } = useLanguage();
  const { staffColor, setStaffColor } = useTheme();
  const connection = useConnectionStatus();
  const now = useNow();
  const summary = shiftSummary(tables, user?.id, now);
  const name = user?.full_name ? label(user.full_name) : user?.username || '';
  const down = connection.status === 'down';

  const toggle = (Icon, text, on, onChange) => <button type="button" role="switch" aria-checked={on} className="ap-kv" onClick={onChange}>
    <span><Icon size={17} aria-hidden="true" />{label(text)}</span><i className="ap-switch" aria-hidden="true" />
  </button>;

  return <>
    <header className="ap-head">
      <div className="ap-grow"><h1 className="ap-title">{label('Smena')}</h1><p className="ap-sub">{name} · {label('Ofitsiant')}</p></div>
      <ConnectionButton ui={ui} />
    </header>
    <div className="ap-scroll" data-testid="ap-shift">
      <div className="ap-hero"><em>{label('Menda ochiq summa')}</em><strong data-testid="ap-open-total">{money(summary.openTotal)} {label('so‘m')}</strong></div>
      <div className="ap-grid ap-stats">
        <div className="ap-card"><em>{label('Mening stollarim soni')}</em><b>{summary.mine}</b></div>
        <div className="ap-card"><em>{label('Zalda band')}</em><b>{summary.occupied} / {summary.total}</b></div>
      </div>
      <div className="ap-card ap-settings">
        <div className="ap-kv"><span><Server size={17} aria-hidden="true" />{label('Server')}</span>
          <b className={down ? 'ap-bad' : 'ap-good'}>{ui(down ? 'Aloqa yo‘q' : 'Aloqa bor')}</b></div>
        {toggle(Moon, 'Tungi rejim', mode === 'dark', onToggleMode)}
        {toggle(List, 'Stollar ro‘yxat ko‘rinishida', asList, onToggleList)}
        {toggle(ImageIcon, 'Menyuda rasmlar', photos, onTogglePhotos)}
        {toggle(Volume2, 'Ovoz', soundEnabled, () => setSoundEnabled(!soundEnabled))}
        <label className="ap-kv"><span><Languages size={17} aria-hidden="true" />{label('Til')}</span>
          <select value={lang} onChange={event => setLang(event.target.value)}>
            {LANGUAGES.map(([code, title]) => <option key={code} value={code}>{title}</option>)}
          </select></label>
        <div className="ap-kv"><span><Palette size={17} aria-hidden="true" />{label('Dastur rangi')}</span>
          <span className="ap-colors">{STAFF_COLORS.map(color => <button key={color.slug} type="button" aria-label={label(color.name)} title={label(color.name)}
            aria-pressed={staffColor === color.slug} style={{ '--ap-swatch': color.swatch }} onClick={() => setStaffColor(color.slug)} />)}</span></div>
        <AdminProfileButton className="ap-kv"><span><UserRound size={17} aria-hidden="true" />{label('Mening profilim')}</span><b>›</b></AdminProfileButton>
      </div>
      <button type="button" className="ap-btn ap-btn--exit" disabled={mutationStatus.pending > 0} onClick={logout}><LogOut size={17} aria-hidden="true" />{label('Chiqish')}</button>
      <p className="ap-note">{label('Stollar sizda qoladi')}</p>
      <p className="ap-note ap-signature">{STAFF_BRAND.name} · {STAFF_BRAND.tagline}</p>
    </div>
  </>;
}
