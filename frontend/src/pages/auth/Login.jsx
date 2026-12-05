import LanguageSelect from '../../components/LanguageSelect';
import JavaPosMark from '../../components/JavaPosMark';
import { STAFF_BRAND } from '../../utils/brand';
import { useUiLabel } from '../../context/LanguageContext';
import React, { useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { readWaiterDesign } from '../waiter/waiterDesign';
import AliposLoginView from './AliposLoginView';
import {
  Lock,
  User,
  ArrowRight,
  Loader2,
  Eye,
  EyeOff,
  ShieldCheck
} from 'lucide-react';

export const Login = ({ onSuccess, onBackToMenu }) => {
  const ui = useUiLabel();
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  // A device switched to the AliPos design (?design=alipos) signs in on the AliPos-style page.
  const [design] = useState(() => readWaiterDesign());

  const handleSubmit = async (e) => {
    if (e) e.preventDefault();
    if (!username.trim() || !password) {
      setError("Iltimos, login va parolni kiriting");
      return;
    }
    setLoading(true);
    setError('');

    try {
      await login(username.trim(), password);
      if (onSuccess) onSuccess();
    } catch (err) {
      setError(err.message || "Login yoki parol noto'g'ri");
    } finally {
      setLoading(false);
    }
  };

  if (design === 'alipos') {
    return <AliposLoginView username={username} setUsername={setUsername} password={password} setPassword={setPassword}
      showPassword={showPassword} setShowPassword={setShowPassword} loading={loading} error={error} onSubmit={handleSubmit} onBackToMenu={onBackToMenu} />;
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-theme-bg text-theme-text">
      <div className="absolute top-3 right-3"><LanguageSelect /></div>
      <div className="w-full max-w-md p-6 sm:p-8 rounded-3xl border border-theme-border bg-theme-surface shadow-2xl space-y-6">
        {/* Brand Header */}
        <div className="text-center space-y-2">
          <JavaPosMark className="w-24 h-24 rounded-3xl mx-auto shadow-lg" />
          <h2 className="text-3xl font-black text-theme-text tracking-tight">{STAFF_BRAND.name}</h2>
          <p className="text-[11px] uppercase tracking-[0.25em] text-theme-muted">{STAFF_BRAND.tagline}</p>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-theme-primary/10 border border-theme-primary/20 text-theme-primary text-xs font-semibold">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>{ui("Xavfsiz Xodimlar Portali")}</span>
          </div>
        </div>

        {error && (
          <div className="p-3.5 rounded-xl bg-red-500/15 border border-red-500/30 text-red-300 text-xs text-center font-medium animate-fade-in">
            ⚠️ {ui(error)}
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="staff-login-username" className="block text-xs font-semibold text-theme-muted mb-1.5">
              {ui("Login (Foydalanuvchi nomi):")}
            </label>
            <div className="relative">
              <User className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-theme-muted" />
              <input
                id="staff-login-username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={ui("Loginni kiriting")}
                autoComplete="username"
                className="w-full pl-10 pr-4 py-3 rounded-xl bg-theme-bg border border-theme-border text-sm text-theme-text placeholder-theme-muted focus:outline-none focus:border-theme-primary transition-colors"
                required
              />
            </div>
          </div>

          <div>
            <label htmlFor="staff-login-password" className="block text-xs font-semibold text-theme-muted mb-1.5">
              {ui("Parol:")}
            </label>
            <div className="relative">
              <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-theme-muted" />
              <input
                id="staff-login-password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={ui("Parolni kiriting")}
                autoComplete="current-password"
                className="w-full pl-10 pr-11 py-3 rounded-xl bg-theme-bg border border-theme-border text-sm text-theme-text placeholder-theme-muted focus:outline-none focus:border-theme-primary transition-colors"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? ui('Parolni yashirish') : ui('Parolni ko‘rsatish')}
                aria-pressed={showPassword}
                className="absolute right-3.5 top-1/2 -translate-y-1/2 text-theme-muted hover:text-white transition-colors"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3.5 rounded-xl bg-theme-primary hover:bg-theme-primary-hover text-slate-950 font-bold text-sm shadow-glow flex items-center justify-center gap-2 active:scale-98 transition-all disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <ArrowRight className="w-4 h-4" />
            )}
            <span>{loading ? ui('Tekshirilmoqda...') : ui('Tizimga kirish')}</span>
          </button>
        </form>

        {onBackToMenu && (
          <div className="text-center pt-2 border-t border-theme-border/60">
            <button
              onClick={onBackToMenu}
              className="text-xs text-theme-muted hover:text-white transition-colors inline-flex items-center gap-1 font-medium"
            >
              {ui("← Bosh sahifaga qaytish")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export default Login;
