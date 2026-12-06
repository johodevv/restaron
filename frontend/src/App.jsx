import { useUiLabel } from './context/LanguageContext';
import React, { useState, useEffect, Suspense, lazy } from 'react';
import { useAuth } from './context/AuthContext';
import { useTheme } from './context/ThemeContext';
import { WebSocketProvider } from './context/WebSocketContext';
import { CartProvider } from './context/CartContext';
import api from './utils/api';
import { applyBrand, isStaffSide, GUEST_TITLE } from './utils/brand';
import { prefetchCustomerMenu } from './utils/menuPrefetch';
import { readWaiterDesign } from './pages/waiter/waiterDesign';

// Components
import Navbar from './components/Navbar';
import ToastContainer from './components/ToastContainer';
import ConnectionBanner from './components/ConnectionBanner';

// Lazy-loaded Pages (Admin, Waiter, Customer, Kitchen/POS)
const CustomerMenu = lazy(() => import('./pages/customer/CustomerMenu'));
const CallWaiterModal = lazy(() => import('./pages/customer/CallWaiterModal'));
const WaiterDashboard = lazy(() => import('./pages/waiter/WaiterDashboard'));
const AdminDashboard = lazy(() => import('./pages/admin/AdminDashboard'));
const DeveloperDashboard = lazy(() => import('./pages/developer/DeveloperDashboard'));
const Login = lazy(() => import('./pages/auth/Login'));
const DunyoLanding = lazy(() => import('./pages/customer/DunyoLanding'));
const TableWaitingVerification = lazy(() => import('./pages/customer/TableWaitingVerification'));
const KitchenDashboard = lazy(() => import('./pages/kitchen/KitchenDashboard'));

const PageLoader = () => (
  <div className="min-h-[40vh] flex items-center justify-center">
    <div className="w-9 h-9 border-3 border-amber-500 border-t-transparent rounded-full animate-spin" />
  </div>
);

const leaveLoginAddress = () => {
  if (window.location.pathname.replace(/\/+$/, '') === '/login') window.history.replaceState({}, '', '/' + window.location.search);
};

export const App = () => {
  const ui = useUiLabel();
  const { user, isWaiter, isChef, isAdmin, isCashier, isDev, loading: authLoading } = useAuth();
  // Staff can bookmark /login; guests keep the menu at every other address.
  const [currentView, setCurrentView] = useState(() =>
    window.location.pathname.replace(/\/+$/, '') === '/login' ? 'login' : 'menu'); // 'menu' | 'login'
  const [waiterOrderOpen, setWaiterOrderOpen] = useState(false);
  // The AliPos waiter screens have their own header and «Смена», so the app bar is not shown over them.
  const [aliposDevice] = useState(() => readWaiterDesign() === 'alipos');

  // Table information from QR token in URL
  const [tableInfo, setTableInfo] = useState(null);
  const [tableUnlocked, setTableUnlocked] = useState(false);
  const [loadingTable, setLoadingTable] = useState(true);

  // Modals & Drawers
  const [callWaiterOpen, setCallWaiterOpen] = useState(false);

  useEffect(() => {
    // Auth yuklanayotgan bo'lsa kutamiz
    if (authLoading) return;

    // Xodim (admin/waiter/chef) login bo'lgan — QR scan kerak emas, darhol ishga tushsin
    if (user) {
      setTableInfo(null);
      setTableUnlocked(false);
      setLoadingTable(false);
      return;
    }

    // URL dan ?table=TOKEN ni tekshirish (faqat mijozlar uchun)
    const params = new URLSearchParams(window.location.search);
    const qrToken = params.get('table');

    // 8 soniyadan keyin qolib ketishining oldini olish
    const timeout = setTimeout(() => setLoadingTable(false), 8000);

    const resolveTable = async () => {
      if (qrToken) {
        // Load the menu screen's code while the table is being checked.
        import('./pages/customer/CustomerMenu').catch(() => {});
        try {
          const tableData = await api.get(`/tables/scan/${qrToken}`);
          prefetchCustomerMenu(tableData.restaurant_id || 1);
          setTableInfo({ ...tableData, qr_token: qrToken });
          // Ruxsatsiz to'g'ridan-to'g'ri kirish (direct access)
          setTableUnlocked(tableData.is_unlocked !== false);
        } catch (e) {
          console.warn('QR token topilmadi:', e);
          setTableInfo(null);
          setTableUnlocked(false);
        }
      } else {
        // Stol skaner qilinmagan -> Asosiy Landing sahifaga kiradi
        setTableInfo(null);
        setTableUnlocked(false);
      }

      clearTimeout(timeout);
      setLoadingTable(false);
    };

    resolveTable();
    return () => clearTimeout(timeout);
  }, [authLoading, user]);

  const handleReturnToLanding = () => {
    setTableInfo(null);
    const url = new URL(window.location);
    url.searchParams.delete('table');
    window.history.pushState({}, '', url);
    setCurrentView('menu');
  };

  const restaurantId = user?.restaurant_id || tableInfo?.restaurant_id || 1;
  const { setActiveThemes, setStaffSide } = useTheme();
  useEffect(() => {
    let cancelled = false;
    api.get(`/restaurants/${restaurantId}`).then(data => {
      if (!cancelled && data.settings?.active_themes?.length) setActiveThemes(data.settings.active_themes);
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [restaurantId, user?.id]);

  // B1: JavaPos for staff, Dunyo Choyxonasi for guests (tab title, icons, phone app)
  const staffSide = isStaffSide({ user, view: currentView, authLoading, hasSession: Boolean(localStorage.getItem('restaron_token')) });
  useEffect(() => { applyBrand(document, staffSide, ui(GUEST_TITLE)); }, [staffSide, ui]);
  useEffect(() => { setStaffSide(staffSide); }, [staffSide]);

  // Xodim login bo'lgan — loadingTable ni kutmaydi (darhol dashboard ko'rsatiladi)
  // Mijoz — auth va tableInfo ikkalasini kutadi
  const showLoading = authLoading || (!user && loadingTable);

  if (showLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-theme-bg text-theme-muted">
        <div className="text-center space-y-3">
          <div className="w-10 h-10 border-4 border-amber-500 border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="text-xs font-semibold tracking-wider uppercase text-theme-text">
            {ui(staffSide ? 'JavaPos yuklanmoqda...' : 'Dunyo Choyxonasi Yuklanmoqda...')}
          </p>
        </div>
      </div>
    );
  }

  return (
    <WebSocketProvider restaurantId={restaurantId} tableId={tableInfo?.id} qrToken={tableInfo?.qr_token}>
      <CartProvider>
        <div className={`${user ? 'staff-viewport' : 'min-h-screen'} bg-theme-bg text-theme-text transition-colors duration-300`}>
          <ToastContainer />

          {/* If user clicked Login */}
          {currentView === 'login' && !user && <ConnectionBanner />}
          {currentView === 'login' && !user && (
            <Suspense fallback={<PageLoader />}>
              <Login
                onSuccess={() => { leaveLoginAddress(); setCurrentView('menu'); }}
                onBackToMenu={() => { leaveLoginAddress(); setCurrentView('menu'); }}
              />
            </Suspense>
          )}

          {/* If Logged in as Staff */}
          {user && (
            <div className="staff-app-shell h-full min-h-0 flex flex-col overflow-hidden">
              <ConnectionBanner />
              <div className={`shrink-0 ${(isWaiter && (waiterOrderOpen || aliposDevice)) || ((isAdmin || isCashier) && !isDev) ? 'hidden' : ''}`}>
                <Navbar currentView={currentView} onNavigate={setCurrentView} />
              </div>
              <main className="flex-1 min-h-0 overflow-auto">
                <Suspense fallback={<PageLoader />}>
                  {/* Ofitsiant faqat zaldagi stollarga xizmat ko'rsatish panelini oladi */}
                  {isWaiter && <WaiterDashboard onOrderViewChange={setWaiterOrderOpen} />}
                  {isChef && <KitchenDashboard />}
                  {/* Admin va Kassir boshqaruv, kassa, POS, Olib ketish va Dastavka panelini oladi */}
                  {isDev ? <DeveloperDashboard /> : ((isAdmin || isCashier) && <AdminDashboard />)}
                  {!isWaiter && !isChef && !isAdmin && !isCashier && !isDev && (
                    <div className="max-w-md mx-auto mt-20 p-6 rounded-2xl bg-theme-card border border-theme-border text-center space-y-2">
                      <p className="text-lg font-bold text-theme-text">{ui("Bu hisob uchun panel yo'q")}</p>
                      <p className="text-sm text-theme-muted">
                        {ui("Oshpaz paneli olib tashlangan — buyurtmalar to'g'ridan-to'g'ri oshxona printeriga chiqadi. Admin bilan bog'laning.")}
                      </p>
                    </div>
                  )}
                </Suspense>
              </main>
            </div>
          )}

          {/* If Not Logged In and NO Table Selected -> Landing Page */}
          {!user && currentView !== 'login' && !tableInfo && (
            <div>
              <Suspense fallback={<PageLoader />}>
                <DunyoLanding
                  onOpenLogin={() => setCurrentView('login')}
                />
              </Suspense>
            </div>
          )}

          {/* If Not Logged In and Table IS Selected */}
          {!user && currentView !== 'login' && tableInfo && (
            <div>
              <Suspense fallback={<PageLoader />}>
                {!tableUnlocked && !tableInfo.is_unlocked ? (
                  <TableWaitingVerification
                    tableInfo={tableInfo}
                    onUnlocked={() => setTableUnlocked(true)}
                    onReturnToLanding={handleReturnToLanding}
                  />
                ) : (
                  <div>
                    <Navbar
                      tableInfo={tableInfo}
                      onOpenCallWaiter={() => setCallWaiterOpen(true)}
                      currentView={currentView}
                      onNavigate={(view) => {
                        if (view === 'landing') handleReturnToLanding();
                        else setCurrentView(view);
                      }}
                      onReturnToLanding={handleReturnToLanding}
                    />

                    <main>
                      <CustomerMenu
                        restaurantId={restaurantId}
                        tableInfo={tableInfo}
                        onOpenCallWaiter={() => setCallWaiterOpen(true)}
                        onReturnToLanding={handleReturnToLanding}
                      />
                    </main>

                    {/* Customer Modals */}
                    <CallWaiterModal
                      isOpen={callWaiterOpen}
                      onClose={() => setCallWaiterOpen(false)}
                      tableId={tableInfo?.id}
                      tableNumber={tableInfo?.number}
                      tableInfo={tableInfo}
                      qrToken={tableInfo?.qr_token}
                    />

                  </div>
                )}
              </Suspense>
            </div>
          )}
        </div>
      </CartProvider>
    </WebSocketProvider>
  );
};

export default App;
