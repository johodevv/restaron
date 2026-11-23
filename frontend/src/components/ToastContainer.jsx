import { useUiLabel } from '../context/LanguageContext';
import React from 'react';
import { useNotifications } from '../context/WebSocketContext';
import { X, Bell, CheckCircle2, AlertCircle } from 'lucide-react';

export const ToastContainer = () => {
  const ui = useUiLabel();
  const { notifications, removeNotification } = useNotifications();

  if (!notifications.length) return null;
  const mobileNotice = notifications.find(n => n.type === 'urgent') ?? notifications[0];

  return (
    <div data-testid="toast-container" className="pointer-events-none fixed inset-x-3 top-2 z-50 flex flex-col gap-3 md:left-auto md:right-4 md:top-4 md:w-full md:max-w-sm">
      {notifications.map((n) => {
        let borderClass = 'border-theme-primary';
        let bgIcon = <Bell className="w-5 h-5 text-theme-primary shrink-0" />;

        if (n.type === 'urgent') {
          borderClass = 'border-red-500 shadow-lg shadow-red-500/20';
          bgIcon = <AlertCircle className="w-5 h-5 text-red-400 shrink-0" />;
        } else if (n.type === 'warning') {
          borderClass = 'border-amber-500 shadow-lg shadow-amber-500/20';
          bgIcon = <AlertCircle className="w-5 h-5 text-amber-400 shrink-0" />;
        } else if (n.type === 'success') {
          borderClass = 'border-emerald-500 shadow-lg shadow-emerald-500/20';
          bgIcon = <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />;
        }

        return (
          <div
            key={n.id}
            className={`${n.id === mobileNotice.id ? 'flex' : 'hidden md:flex'} items-start gap-2 rounded-xl glass-card border ${borderClass} bg-theme-surface/95 py-2 pl-3 pr-1 shadow-lg backdrop-blur-md text-theme-text md:gap-3 md:p-4`}
          >
            {bgIcon}
            <div role={n.type === 'urgent' ? 'alert' : 'status'} className="flex-1 min-w-0">
              <h4 className="font-semibold text-sm leading-tight text-white mb-1">
                {ui(n.title, ...(n.titleArgs || []))}
              </h4>
              <p className={`text-xs text-theme-muted break-words ${n.type === 'warning' || n.type === 'urgent' ? 'line-clamp-3' : 'line-clamp-2'}`}>
                {n.customMessage ? n.message : ui(n.message, ...(n.messageArgs || []))}
              </p>
            </div>
            <button
              onClick={() => removeNotification(n.id)}
              aria-label={ui('Yopish')}
              className="pointer-events-auto flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center text-theme-muted hover:text-white"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
};

export default ToastContainer;
