import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import ErrorBoundary from './components/ErrorBoundary';
import AppDialogHost from './components/AppDialog';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { LanguageProvider } from './context/LanguageContext';
// Local @fontsource offline fonts
import '@fontsource/inter/300.css';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';

import '@fontsource/outfit/400.css';
import '@fontsource/outfit/500.css';
import '@fontsource/outfit/600.css';
import '@fontsource/outfit/700.css';
import '@fontsource/outfit/800.css';

import '@fontsource/playfair-display/600.css';
import '@fontsource/playfair-display/700.css';
import '@fontsource/playfair-display/600-italic.css';

import './index.css';
import './staffLight.css';
import { connectionMonitor } from './utils/connectionStatus';
import { registerServiceWorker } from './utils/serviceWorker';

connectionMonitor.start();
// No browser right-click menu (Back, Print, Translate…) on the till; text fields keep it for copy and paste.
document.addEventListener('contextmenu', event => {
  if (!event.target.closest?.('input, textarea, [contenteditable="true"]')) event.preventDefault();
});
registerServiceWorker();

function AccountLanguageProvider({ children }) {
  const { user } = useAuth();
  return <LanguageProvider user={user}>{children}</LanguageProvider>;
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <AuthProvider>
        <ThemeProvider>
          <AccountLanguageProvider>
            <App />
            <AppDialogHost />
          </AccountLanguageProvider>
        </ThemeProvider>
      </AuthProvider>
    </ErrorBoundary>
  </React.StrictMode>
);
