import React from 'react';
import { Eye, EyeOff, Loader2, Lock, User } from 'lucide-react';
import JavaPosMark from '../../components/JavaPosMark';
import { useLanguage } from '../../context/LanguageContext';
import { useConnectionStatus } from '../../hooks/useConnectionStatus';
import { STAFF_BRAND } from '../../utils/brand';
import { AliposRoot, ModeButton } from '../waiter/alipos/AliposFrame';
import { LANGUAGES, useAliposMode } from '../waiter/alipos/aliposMode';

/** The AliPos-style staff sign-in (S5a). Signing in itself stays in Login.jsx; this only draws it. */
export default function AliposLoginView({ username, setUsername, password, setPassword, showPassword, setShowPassword, loading, error, onSubmit, onBackToMenu }) {
  const { lang, setLang, ui } = useLanguage();
  const [mode, toggleMode] = useAliposMode();
  const down = useConnectionStatus().status === 'down';
  return (
    <AliposRoot mode={mode} className="ap-login" data-testid="ap-login">
      <div className="ap-login-top">
        <span className="ap-conn" data-status={down ? 'down' : 'ok'}><i aria-hidden="true" />{ui(down ? 'Aloqa yo‘q' : 'Aloqa bor')}</span>
        <select value={lang} onChange={event => setLang(event.target.value)} aria-label={ui('Tilni tanlash')}>
          {LANGUAGES.map(([code, title]) => <option key={code} value={code}>{title}</option>)}
        </select>
        <ModeButton mode={mode} onToggle={toggleMode} label={ui} />
      </div>
      <form className="ap-login-body" onSubmit={onSubmit}>
        <JavaPosMark className="ap-mark" />
        <div>
          <h1>{STAFF_BRAND.name}</h1>
          <p className="ap-sub">{STAFF_BRAND.tagline}</p>
        </div>
        <p className="ap-sub">{ui('Xodimlar uchun kirish')}</p>
        {error && <p className="ap-error" role="alert">{ui(error)}</p>}
        <label className="ap-field"><User size={17} aria-hidden="true" />
          <input type="text" value={username} onChange={event => setUsername(event.target.value)} required autoComplete="username"
            id="staff-login-username" aria-label={ui('Login (Foydalanuvchi nomi):')} placeholder={ui('Login')} />
        </label>
        <div className="ap-field"><Lock size={17} aria-hidden="true" />
          <input type={showPassword ? 'text' : 'password'} value={password} onChange={event => setPassword(event.target.value)} required autoComplete="current-password"
            id="staff-login-password" aria-label={ui('Parol:')} placeholder={ui('Parol')} />
          <button type="button" className="ap-eye" onClick={() => setShowPassword(!showPassword)} aria-pressed={showPassword}
            aria-label={showPassword ? ui('Parolni yashirish') : ui('Parolni ko‘rsatish')}>
            {showPassword ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
          </button>
        </div>
        <button type="submit" className="ap-btn ap-btn--pri" disabled={loading}>
          {loading && <Loader2 size={17} className="animate-spin" aria-hidden="true" />}
          {ui(loading ? 'Tekshirilmoqda...' : 'Tizimga kirish')}
        </button>
        {onBackToMenu && <button type="button" className="ap-link" onClick={onBackToMenu}>{ui('← Bosh sahifaga qaytish')}</button>}
      </form>
    </AliposRoot>
  );
}
