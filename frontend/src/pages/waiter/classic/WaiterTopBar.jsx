
import AdminProfileButton from '../../../components/AdminProfileButton';
import ConnectionIndicator from '../../../components/ConnectionIndicator';
import React from 'react';
import { counterOrderLabels } from '../../../utils/counterOrders';
import { UtensilsCrossed, BellRing, CheckCircle2, User, Volume2, VolumeX, ShoppingBag, Bike, ArrowLeft } from 'lucide-react';

/** Top bar: order type (admin till) or «Stollar», calls, ready dishes, sound, profile. */
export default function WaiterTopBar({ pos }) {
  const { activeTab, browsingTables, calls, connected, goToTables, label, modeSwitchBusy, orderType, readyOrders, selectAdminOrderMode, setActiveTab, setSoundEnabled, soundEnabled, useAdminOrderModes, user } = pos;
  return (
    <header className={`min-h-[52px] py-1 bg-emerald-950/80 border-b border-emerald-800/60 px-2 sm:px-4 flex items-center justify-between shadow-lg backdrop-blur-md shrink-0 ${useAdminOrderModes ? 'flex-wrap gap-2' : ''}`}>
        <div className={`flex items-center gap-1.5 min-w-0 ${useAdminOrderModes ? 'flex-wrap' : ''}`}>
          {useAdminOrderModes ? <nav aria-label={label('Buyurtma turi')} className="flex flex-wrap items-center gap-1.5">
            {[
              { type: 'table', text: 'Stollar', Icon: UtensilsCrossed },
              { type: 'takeaway', text: 'Olib ketish', Icon: ShoppingBag },
              { type: 'delivery', text: 'Yetkazib berish', Icon: Bike },
            ].map(({ type, text, Icon }) => <button key={type} type="button" data-testid={`pos-mode-${type}`} aria-pressed={activeTab === 'pos' && orderType === type} disabled={modeSwitchBusy} onClick={() => selectAdminOrderMode(type)} className={`min-h-[44px] flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-black border transition-colors disabled:opacity-50 ${activeTab === 'pos' && orderType === type ? 'bg-emerald-600 border-emerald-500 text-white' : 'bg-slate-900 border-slate-700 text-slate-200 hover:border-emerald-500'}`}>
              <Icon className="w-4 h-4" /><span lang={type !== 'table' ? 'ru' : undefined}>{counterOrderLabels[type] || label(text)}</span>
            </button>)}
          </nav> : <>
          {/* "Stollar" — chaqiruvlar yoki tayyor taomlardan POS ekraniga
              qaytish tugmasi. */}
          <button
            onClick={goToTables}
            className={`min-h-[44px] flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-black transition-all active:scale-95 ${activeTab === 'pos'
                ? 'bg-emerald-600 text-white shadow-md'
                : 'bg-black/40 border border-emerald-800/40 text-slate-300 hover:text-white'
              }`}
          >
            {activeTab === 'pos' && !browsingTables ? <ArrowLeft className="w-4 h-4" /> : <UtensilsCrossed className="w-4 h-4" />}
            <span>{label("Stollar")}</span>
          </button>
          </>}
        </div>

        {/* Right Info: Chaqiruvlar badgi, Waiter Name, Sound toggle */}
        <div className="flex items-center gap-1 sm:gap-2">
          {/* Chaqiruvlar Tab Button */}
          {user?.role !== 'cashier' && <button
            onClick={() => setActiveTab('calls')}
            aria-label={`${label('Chaqiruvlar')}${calls.length ? ` (${calls.length})` : ''}`}
            className={`relative min-w-[44px] min-h-[44px] flex items-center justify-center gap-1 px-2 lg:px-3.5 py-2 rounded-xl text-sm font-bold transition-all ${activeTab === 'calls'
                ? 'bg-amber-500 text-slate-950'
                : calls.length ? 'bg-amber-500/20 border border-amber-500 text-amber-200' : 'bg-slate-900 border border-slate-800 text-slate-300 hover:bg-slate-850'
              }`}
          >
            <BellRing className="w-4 h-4" />
            <span className="hidden lg:inline">{label("Chaqiruvlar")}</span>
            {calls.length > 0 && (
              <span className="w-6 h-6 rounded-full bg-red-600 text-white text-xs font-black flex items-center justify-center animate-pulse">
                {calls.length}
              </span>
            )}
          </button>}

          {/* Tayyor taomlar Tab Button */}
          <button
            onClick={() => setActiveTab('ready')}
            aria-label={`${label('Tayyor')}${readyOrders.length ? ` (${readyOrders.length})` : ''}`}
            className={`relative min-w-[44px] min-h-[44px] flex items-center justify-center gap-1 px-2 lg:px-3.5 py-2 rounded-xl text-sm font-bold transition-all ${activeTab === 'ready'
                ? 'bg-emerald-500 text-slate-950'
                : 'bg-slate-900 border border-slate-800 text-slate-300 hover:bg-slate-850'
              }`}
          >
            <CheckCircle2 className="w-4 h-4" />
            <span className="hidden lg:inline">{label("Tayyor")}</span>
            {readyOrders.length > 0 && (
              <span className="w-6 h-6 rounded-full bg-emerald-600 text-white text-xs font-black flex items-center justify-center">
                {readyOrders.length}
              </span>
            )}
          </button>

          <ConnectionIndicator />

          {/* Sound toggle */}
          <button
            onClick={() => setSoundEnabled(!soundEnabled)}
            className="min-w-[44px] min-h-[44px] p-2.5 rounded-xl bg-black/30 border border-slate-800 text-slate-400 hover:text-white flex items-center justify-center"
            title={label("Ovozli signallar")}
          >
            {soundEnabled ? <Volume2 className="w-5 h-5 text-emerald-400" /> : <VolumeX className="w-5 h-5" />}
          </button>

          {/* Waiter Info */}
          <AdminProfileButton className="hidden lg:flex items-center gap-2 pl-2 border-l border-emerald-800/60">
            <div className="w-8 h-8 rounded-lg bg-emerald-500/20 text-emerald-400 flex items-center justify-center text-sm font-bold">
              <User className="w-4 h-4" />
            </div>
            <div className="hidden md:block text-left">
              <p className="text-sm font-bold text-white leading-tight">
                {user?.full_name ? label(user.full_name) : user?.username || label('Ofitsiant')}
              </p>
              <p className={`text-xs font-semibold ${connected ? 'text-emerald-400/90' : 'text-red-400/90'}`}>
                {connected ? '●' : '○'} {label(connected ? 'Faol' : "Nofaol (aloqa yo'q)")}
              </p>
            </div>
          </AdminProfileButton>
        </div>
      </header>
  );
}
