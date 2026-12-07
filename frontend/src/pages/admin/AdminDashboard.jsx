import { useLanguage } from '../../context/LanguageContext';
import React, { useState, useEffect, useRef, useCallback } from 'react';
import api from '../../utils/api';
import { createPortal } from 'react-dom';
import { useDialogFocus } from '../../hooks/useDialogFocus';
import { useNavigationOverlay } from '../../hooks/useNavigationOverlay';
import { usePanelHistory } from '../../hooks/usePanelHistory';
import { createRefreshScheduler } from '../../utils/refreshScheduler';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/ThemeContext';
import { useWebSocket } from '../../context/WebSocketContext';
import BillModal from '../../components/BillModal';
import CheckoutModal from '../../components/CheckoutModal';
import ThermalReceiptModal from '../../components/ThermalReceiptModal';
import TablesTab from './TablesTab';
import StaffDismissDialog from '../../components/StaffDismissDialog';
import StaffStatusFilter, { staffStatuses } from '../../components/StaffStatusFilter';
import StaffCredentialsDialog from '../../components/StaffCredentialsDialog';
import { AdminSectionNavigation, isManagementTab, isReportTab } from '../../components/AdminNavigation';
import StaffRail from '../../components/StaffRail';
import { resolveQrBaseUrl } from '../../utils/tableDirectory';
import { DebtsTab } from './DebtsTab';
import { ReceiptsArchiveTab } from './ReceiptsArchiveTab';
import { PaymentsReportTab } from './PaymentsReportTab';
import { WaiterKpiTab } from './WaiterKpiTab';
import { RestaurantSettingsTab } from './RestaurantSettingsTab';
import KitchenCancellationsTab from './KitchenCancellationsTab';
import KitchenCancellationsReport from './reports/alipos/KitchenCancellationsReport';
import { ReportPeriodProvider, ReportPeriodBar } from './reports/ReportPeriodContext';
import ReportOverview from './reports/ReportOverview';
import ReportWorkspace from './reports/ReportWorkspace';
import { AliposReportNav, AliposReportPage } from './reports/alipos/AliposReports';
import { useReportsState } from './reports/alipos/useReportsState';
const POSView = React.lazy(() => import('./POSView'));
import BookingModal from '../../components/BookingModal';
import {
  LayoutDashboard,
  ShoppingBag,
  Bike,
  UtensilsCrossed,
  Table as TableIcon,
  Users,
  Settings,
  Plus,
  Trash2,
  Edit2,
  Download,
  Check,
  RefreshCw,
  Sparkles,
  QrCode,
  Printer,
  Copy,
  ExternalLink,
  X,
  Upload,
  Wifi,
  Layers,
  Clock,
  Flame,
  CheckCircle,
  CheckCircle2,
  AlertTriangle,
  FileImage,
  Receipt,
  UserMinus,
  BellRing,
  ShieldCheck,
  Lock,
  Wallet,
  Archive,
  FileSpreadsheet,
  Trophy,
  Palette,
  ShoppingCart,
  CreditCard,
  MapPin,
  Calendar
} from 'lucide-react';
import { appAlert, appConfirm, appPrompt } from '../../utils/appDialog';

export const AdminDashboard = () => {
  const { ui, getCategoryName, getDishName } = useLanguage();
  const panelRef = useRef(null);
  const { user } = useAuth();
  const { activeThemes, setActiveThemes, allThemes } = useTheme();
  const { addEventListener, playChime } = useWebSocket();
  const [tab, setTab] = useState('pos'); // 'pos' | 'tables' | 'receipts' | 'staff' | 'debts' | 'overview' | ...
  useEffect(() => {
    if (tab === 'reviews') setTab('payments');
    if (tab === 'receipts' && user?.role !== 'admin') setTab('pos');
  }, [tab, user?.role]);
  const visibleTabRef = useRef(tab);
  visibleTabRef.current = tab;
  const [returnToTablesToken, setReturnToTablesToken] = useState(0);
  const posLeaveGuardRef = useRef(null);
  // AliPoster report screens (S8) when the till design is on.
  const reports = useReportsState(user?.role);
  const aliposReports = reports.enabled && isReportTab(tab);
  const aliposHome = aliposReports && (tab === 'overview' || tab === 'payments');
  useEffect(() => {
    panelRef.current?.closest('main')?.scrollTo({ top: 0 });
    panelRef.current?.querySelector('.admin-page-content')?.scrollTo({ top: 0, left: 0 });
  }, [tab, reports.view]);

  const restaurantId = user?.restaurant_id || 1;

  // State
  const [categories, setCategories] = useState([]);
  const [tables, setTables] = useState([]);
  const [tablesError, setTablesError] = useState('');
  const [staff, setStaff] = useState([]);
  const [staffStatus, setStaffStatus] = useState('active');
  const visibleStaff = staff.filter(person => staffStatus === 'all' || person.employment_status === staffStatus);
  const [waiterCalls, setWaiterCalls] = useState([]);
  const [recentOrders, setRecentOrders] = useState([]);
  const [loading, setLoading] = useState(true);

  // Bill Modal state
  const [billModalOpen, setBillModalOpen] = useState(false);
  // Kassa: to'lovni admin panelda qabul qilamiz (kassada o'tirgan xodim shu yerda ishlaydi)
  const [checkoutOrder, setCheckoutOrder] = useState(null);
  const [checkoutTableLabel, setCheckoutTableLabel] = useState('');
  const [thermalOpen, setThermalOpen] = useState(false);
  const [thermalRawText, setThermalRawText] = useState('');
  const [thermalPrintDocument, setThermalPrintDocument] = useState(null);
  const [thermalTitle, setThermalTitle] = useState('Chek');
  const [selectedBillTable, setSelectedBillTable] = useState(null);
  const [staffActionLoading, setStaffActionLoading] = useState(null);
  const [staffNotice, setStaffNotice] = useState(null);
  const [staffToDismiss, setStaffToDismiss] = useState(null);
  const [staffPurge, setStaffPurge] = useState(false);
  const [staffCredentials, setStaffCredentials] = useState(null);
  const [staffDismissError, setStaffDismissError] = useState('');

  // Booking Modal state
  const [bookingModalOpen, setBookingModalOpen] = useState(false);
  const [selectedBookingTable, setSelectedBookingTable] = useState(null);

  // Network & Host Settings for QR codes
  const [lanInfo, setLanInfo] = useState(null);
  const [internetCheck, setInternetCheck] = useState({ pending: false, message: '' });
  const checkServerInternet = async () => {
    setInternetCheck({ pending: true, message: '' });
    try {
      const result = await api.get('/stats/server-internet', { timeoutMs: 8000 });
      const internet = result.internet === 'reachable'
        ? ui('Server internetga chiqa olyapti.')
        : ui('Server internet orqali tashqi manzillarga ulana olmadi.');
      const site = {
        reachable: ui('Sayt manzili (domen) ham javob beryapti.'),
        unreachable: ui('Sayt manzili (domen) javob bermadi: mijozlar QR menyuni internet orqali ocha olmasligi mumkin. Cloudflare tunnelini tekshiring.'),
        not_configured: ui('Sayt manzili (domen) sozlanmagan.'),
      }[result.public_site] || '';
      setInternetCheck({ pending: false, message: [internet, site].filter(Boolean).join(' ') });
    } catch (error) {
      setInternetCheck({ pending: false, message: error.message });
    }
  };
  const [qrBaseUrl, setQrBaseUrl] = useState(() =>
    resolveQrBaseUrl(localStorage.getItem('restaron_qr_base_url'), null, window.location.origin));

  // Staff creation state
  const [newStaffUsername, setNewStaffUsername] = useState('');
  const [newStaffFullName, setNewStaffFullName] = useState('');
  const [newStaffPassword, setNewStaffPassword] = useState('');
  const [newStaffRole, setNewStaffRole] = useState('waiter');
  const [loginOwner, setLoginOwner] = useState(null);
  const newStaffNameRef = useRef(null);

  // Zonalar (stol kategoriyalari): Zal, Terrassa, 2-qavat, VIP
  const [zones, setZones] = useState([]);
  // Category Modal States (Add & Edit)
  const [showCategoryModal, setShowCategoryModal] = useState(false);
  const [editingCategory, setEditingCategory] = useState(null);
  const [categoryName, setCategoryName] = useState('');
  const [categoryIcon, setCategoryIcon] = useState('🍽️');
  const [categoryNameRu, setCategoryNameRu] = useState('');
  const [categoryNameEn, setCategoryNameEn] = useState('');
  const [categoryNameCyrillic, setCategoryNameCyrillic] = useState('');
  // Bosh sahifada ko'rsatilsinmi (yangi kategoriya uchun sukut: yo'q)
  const [categoryShowOnLanding, setCategoryShowOnLanding] = useState(false);

  // Dish Modal States (Add & Edit)
  const [showDishModal, setShowDishModal] = useState(false);
  const [editingDish, setEditingDish] = useState(null);
  const [dishName, setDishName] = useState('');
  const [dishTranslations, setDishTranslations] = useState({});
  const [dishNameCyrillic, setDishNameCyrillic] = useState('');
  const [dishPrice, setDishPrice] = useState('');
  const [dishCategory, setDishCategory] = useState('');
  const [dishKitchenStation, setDishKitchenStation] = useState('hot_kitchen');
  // Tortiladigan taom (baliq, go'sht): narx 1 kg uchun
  const [dishIsWeighted, setDishIsWeighted] = useState(false);
  const [dishUnit, setDishUnit] = useState('kg');
  const [dishDescription, setDishDescription] = useState('');
  const [dishDescriptionCyrillic, setDishDescriptionCyrillic] = useState('');
  const [dishPrepTime, setDishPrepTime] = useState(15);
  const [dishCalories, setDishCalories] = useState('');
  const [dishImageUrl, setDishImageUrl] = useState('');
  const [dishImageFile, setDishImageFile] = useState(null);
  const [dishIsFeatured, setDishIsFeatured] = useState(false);
  const [dishIsAvailable, setDishIsAvailable] = useState(true);
  const [dishShowOnCustomerMenu, setDishShowOnCustomerMenu] = useState(true);
  const [dishShowInRecommendations, setDishShowInRecommendations] = useState(false);
  const [savingRecommendationId, setSavingRecommendationId] = useState(null);
  const [savingDish, setSavingDish] = useState(false);

  const categoryDialogRef = useDialogFocus(showCategoryModal, () => setShowCategoryModal(false));
  const dishDialogRef = useDialogFocus(showDishModal, () => setShowDishModal(false));
  useNavigationOverlay('menu-category', showCategoryModal, setShowCategoryModal);
  useNavigationOverlay('menu-dish', showDishModal, setShowDishModal);
  usePanelHistory(true, { tab }, state => {
    const restore = () => setTab(state.tab);
    if (tab === 'pos' && state.tab !== tab && posLeaveGuardRef.current) return posLeaveGuardRef.current(restore);
    restore();
    return true;
  }, () => !savingDish && !staffActionLoading);
  const [printerSettings, setPrinterSettings] = useState(null);
  useEffect(() => {
    if (!showDishModal) return;
    let active = true;
    setPrinterSettings(null);
    api.get(`/restaurants/${restaurantId}`).then(data => {
      if (active) setPrinterSettings(data.settings || {});
    }).catch(() => { if (active) setPrinterSettings(null); });
    return () => { active = false; };
  }, [showDishModal, restaurantId]);
  const stationPrinter = printerSettings && ({
    hot_kitchen: printerSettings.printer_kitchen1_name,
    cold_kitchen: printerSettings.printer_kitchen2_name,
    bar: printerSettings.printer_bar_name || printerSettings.printer_customer_name,
    customer_only: printerSettings.printer_customer_name,
    all_kitchens: [printerSettings.printer_kitchen1_name, printerSettings.printer_kitchen2_name]
      .map(name => name || 'Belgilanmagan').join(' / '),
  })[dishKitchenStation];

  const loadAll = async () => {
    try {
      const [menuData, tablesData, staffData, callsData, lanData, zonesData, ordersData] = await Promise.all([
        api.get(`/menu/full/${restaurantId}`).catch(() => []),
        api.get(`/tables/?restaurant_id=${restaurantId}`).catch(error => { setTablesError(error.message); return null; }),
        (user?.role === 'cashier' ? Promise.resolve([]) : api.get(`/users/?restaurant_id=${restaurantId}`)).catch(error => {
          setStaffNotice({ type: 'error', message: error.message || 'Xodimlar ro‘yxatini yuklab bo‘lmadi.' });
          return null;
        }),
        (user?.role === 'cashier' ? Promise.resolve([]) : api.get(`/orders/calls?restaurant_id=${restaurantId}`)).catch(() => []),
        (user?.role === 'cashier' ? Promise.resolve(null) : api.get('/stats/lan-info')).catch(() => null),
        api.get(`/tables/zones?restaurant_id=${restaurantId}`).catch(() => []),
        api.get(`/orders/?restaurant_id=${restaurantId}&active_only=true&limit=300`).catch(() => []),
      ]);

      setCategories(menuData || []);
      if (tablesData !== null) { setTables(tablesData || []); setTablesError(''); }
      setZones(zonesData || []);
      if (staffData) setStaff(staffData);
      setWaiterCalls(callsData || []);
      setRecentOrders(ordersData || []);

      if (lanData) {
        setLanInfo(lanData);
        const resolved = resolveQrBaseUrl(localStorage.getItem('restaron_qr_base_url'), lanData, window.location.origin);
        setQrBaseUrl(resolved);
        localStorage.setItem('restaron_qr_base_url', resolved);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const refreshTimerRef = useRef(null);

  // Faqat o'zgargan qismlarni (stollar, buyurtmalar, statistika) yengil va debounced yangilash
  useEffect(() => {
    const refresh = createRefreshScheduler(async () => {
      // The POS child owns its own snapshot. Only these parent views use this data.
      const view = visibleTabRef.current;
      if (!['overview', 'tables'].includes(view)) return;
      try {
        const [tablesData, ordersData, callsData] = await Promise.all([
          api.get(`/tables/?restaurant_id=${restaurantId}`).catch(() => null),
          view === 'tables' ? api.get(`/orders/?restaurant_id=${restaurantId}&active_only=true&limit=300`).catch(() => null) : null,
          view === 'overview' && user?.role !== 'cashier' ? api.get(`/orders/calls?restaurant_id=${restaurantId}`).catch(() => null) : null,
        ]);
        if (refresh.disposed) return;
        if (tablesData) setTables(tablesData);
        if (ordersData) setRecentOrders(ordersData);
        if (callsData) setWaiterCalls(callsData);
      } catch (err) {
        console.error('Lightweight refresh error:', err);
      }
    }, { delay: 350 });
    refreshTimerRef.current = refresh;
    return () => refresh.dispose();
  }, [restaurantId, user?.role]);
  const refreshOrdersAndTables = useCallback(() => refreshTimerRef.current?.schedule(), []);

  useEffect(() => {
    if (tab === 'overview' || tab === 'tables') refreshOrdersAndTables();
  }, [tab, refreshOrdersAndTables]);

  const needsManagementData = ['tables', 'staff', 'settings', 'menu'].includes(tab);
  const loadedManagementFor = useRef(null);
  useEffect(() => {
    if (!needsManagementData || loadedManagementFor.current === restaurantId) return;
    loadedManagementFor.current = restaurantId;
    loadAll();
  }, [needsManagementData, restaurantId]);

  useEffect(() => {
    const unsubscribe = addEventListener('*', (event) => {
      if (event.type === 'call_waiter' || event.type === 'call_completed') {
        if (user?.role === 'cashier') return;
        if (visibleTabRef.current === 'overview') refreshOrdersAndTables();
      } else if (event.type === 'stop_list_updated') {
        setCategories(groups => groups.map(group => ({ ...group, items: (group.items || []).map(item =>
          item.id === event.item_id ? { ...item, is_stop_list: event.is_stop_list, is_available: event.is_available } : item) })));
      } else if (event.type === 'table_status_updated') {
        const nextStatus = event.new_status || event.status;
        setTables((prev) =>
          prev.map((t) =>
            t.id === event.table_id
              ? {
                  ...t,
                  status: nextStatus || t.status,
                  is_occupied: event.is_occupied !== undefined ? event.is_occupied : (nextStatus === 'occupied'),
                }
              : t
          )
        );
        refreshOrdersAndTables();
      } else if (
        event.type === 'new_order' ||
        event.type === 'order_updated' ||
        event.type === 'order_paid' ||
        event.type === 'order_cancelled' ||
        event.type === 'kitchen_item_cancelled' ||
        event.type === 'kitchen_ticket' ||
        event.type === 'table_cleared' ||
        event.type === 'table_guest_arrived' ||
        event.type === 'table_unlocked' ||
        event.type === 'order_delivered' ||
        event.type === 'order_ready' ||
        event.type === 'order_status_updated' ||
        event.type === 'bill_paid'
      ) {
        refreshOrdersAndTables();
      }
    });

    return () => {
      unsubscribe();
    };
  }, [restaurantId, addEventListener, refreshOrdersAndTables]);

  useEffect(() => {
    const resume = () => { if (document.visibilityState === 'visible') refreshOrdersAndTables(); };
    window.addEventListener('restaron:ws-open', resume);
    document.addEventListener('visibilitychange', resume);
    return () => { window.removeEventListener('restaron:ws-open', resume); document.removeEventListener('visibilitychange', resume); };
  }, [refreshOrdersAndTables]);

  // Handle Table Unlock (Tasdiqlash)
  const handleUnlockTable = async (tableId) => {
    try {
      await api.post(`/tables/${tableId}/unlock`, {});
      await loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Stolni tasdiqlashda xatolik yuz berdi')));
    }
  };

  // Remove dismissed staff from the list while preserving their accounting history.
  const handleDeleteStaff = (staffId, permanent = false) => {
    setStaffDismissError('');
    setStaffPurge(permanent);
    setStaffToDismiss(staff.find(person => person.id === staffId) || null);
  };
  const confirmDismissStaff = async () => {
    if (!staffToDismiss || staffActionLoading !== null) return;
    const target = staffToDismiss;
    setStaffActionLoading(target.id);
    setStaffDismissError('');
    try {
      await api.delete(`/users/${target.id}${staffPurge ? '/account' : ''}`);
      setStaff(previous => staffPurge
        ? previous.filter(person => person.id !== target.id)
        : previous.map(person => person.id === target.id ? { ...person, is_active: false, employment_status: 'dismissed' } : person));
      setStaffToDismiss(null);
      setStaffNotice({ type: 'success', message: staffPurge
        ? 'Akkaunt o‘chirildi. Savdo va ish tarixi saqlandi.'
        : ui("{0} bo‘shatildi. Ish tarixi saqlandi.", target.full_name || target.username) });
    } catch (err) {
      setStaffDismissError(err.message || 'Amal bajarilmadi. Qayta urinib ko‘ring.');
    } finally { setStaffActionLoading(null); }
  };

  // Handle Resolve Call
  const handleResolveCall = async (callId) => {
    try {
      await api.post(`/orders/calls/${callId}/resolve`);
      await loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Xatolik')));
    }
  };

  // Kassa: stolning ochiq buyurtmasini topib, to'lov oynasini ochadi
  const handleOpenCheckout = async (t) => {
    try {
      const orders = await api.get(`/orders/table/${t.id}/active`);
      const open = (orders || []).find((o) => !o.is_paid);
      if (!open) {
        appAlert(ui("Stol #{0} da to'lanmagan buyurtma yo'q.", t.number));
        return;
      }
      setCheckoutTableLabel(ui("Stol #{0}", t.number));
      setCheckoutOrder(open);
    } catch (err) {
      appAlert((ui(err.message) || ui('Buyurtmani olishda xatolik')));
    }
  };

  const handleOpenBill = (t) => {
    setSelectedBillTable(t);
    setBillModalOpen(true);
  };

  // Direct print bill to Printer 1 (Kassa / Mijoz cheki)
  const handleDirectPrintBill = async (tableId, tableNumber) => {
    try {
      const res = await api.post(`/tables/${tableId}/print-bill`);
      // Printerga yuborilmagan bo'lsa ham chek matnini ko'rsatamiz —
      // kassir uni brauzerdan chiqara oladi.
      if (res?.raw_text) {
        setThermalRawText(res.raw_text);
        setThermalPrintDocument(res.print_document || null);
        setThermalTitle(ui("Hisob Cheki — Stol #{0}", tableNumber));
        setThermalOpen(true);
      }
      if (!res?.success) {
        appAlert((ui(res?.message) || ui(`Printerga yuborib bo'lmadi. Chek ekranda ko'rsatildi.`)));
      }
    } catch (err) {
      appAlert((ui(`Chek chiqarishda xatolik: `) + (ui(err.message) || '')));
    }
  };

  // WebSocket: real-time buyurtmalar va oshxona printeriga yuborilgan cheklar monitoringi
  useEffect(() => {
    const unsub = addEventListener('*', (event) => {
      if (event.type === 'kitchen_ticket' || event.type === 'order_to_kitchen') {
        if (playChime) playChime('urgent');
      }
    });
    return () => unsub();
  }, [addEventListener, playChime]);

  const reloadTables = async () => {
    try {
      const [nextTables, nextZones] = await Promise.all([
        api.get(`/tables/?restaurant_id=${restaurantId}`),
        api.get(`/tables/zones?restaurant_id=${restaurantId}`),
      ]);
      setTables(nextTables || []);
      setZones(nextZones || []);
      setTablesError('');
    } catch (error) { setTablesError(error.message); throw error; }
  };

  // ─── CATEGORY MANAGEMENT ──────────────────────────────────────────
  const handleOpenAddCategory = () => {
    setEditingCategory(null);
    setCategoryName('');
    setCategoryIcon('🍽️');
    setCategoryNameRu('');
    setCategoryNameEn('');
    setCategoryNameCyrillic('');
    // Yangi kategoriya bosh sahifada ko'rinmaydi — admin o'zi yoqadi
    setCategoryShowOnLanding(false);
    setShowCategoryModal(true);
  };

  const handleOpenEditCategory = (cat) => {
    setEditingCategory(cat);
    setCategoryName(cat.name || '');
    setCategoryIcon(cat.icon || '🍽️');
    setCategoryNameRu(cat.name_ru || '');
    setCategoryNameEn(cat.name_en || '');
    setCategoryNameCyrillic(cat.name_cyrillic || '');
    setCategoryShowOnLanding(cat.show_on_landing === true);
    setShowCategoryModal(true);
  };

  const handleSaveCategory = async (e) => {
    e.preventDefault();
    if (!categoryName.trim()) return;

    try {
      if (editingCategory) {
        // Update
        await api.patch(`/menu/categories/${editingCategory.id}`, {
          name: categoryName.trim(),
          icon: categoryIcon.trim() || '🍽️',
          name_ru: categoryNameRu.trim() || undefined,
          name_en: categoryNameEn.trim() || undefined,
          name_cyrillic: categoryNameCyrillic.trim() || undefined,
          show_on_landing: categoryShowOnLanding,
        });
      } else {
        // Create
        await api.post('/menu/categories', {
          restaurant_id: restaurantId,
          name: categoryName.trim(),
          icon: categoryIcon.trim() || '🍽️',
          name_ru: categoryNameRu.trim() || undefined,
          name_en: categoryNameEn.trim() || undefined,
          name_cyrillic: categoryNameCyrillic.trim() || undefined,
          show_on_landing: categoryShowOnLanding,
          sort_order: categories.length,
        });
      }
      setShowCategoryModal(false);
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Kategoriyani saqlashda xatolik')));
    }
  };

  // Bosh sahifada (choyxona menyusida) shu kategoriya ko'rsatiladimi
  const handleToggleLanding = async (cat) => {
    try {
      await api.patch(`/menu/categories/${cat.id}`, {
        show_on_landing: !(cat.show_on_landing !== false),
      });
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Xatolik')));
    }
  };

  const handleToggleCustomerMenu = async (item) => {
    try {
      await api.patch(`/menu/items/${item.id}`, {
        show_on_customer_menu: item.show_on_customer_menu === false,
      });
      loadAll();
    } catch (error) {
      appAlert((ui(error.message) || ui('Mijoz menyusi tanlovini saqlab bo‘lmadi')));
    }
  };

  const handleToggleRecommendation = async (item) => {
    if (savingRecommendationId !== null) return;
    setSavingRecommendationId(item.id);
    try {
      const updated = await api.patch(`/menu/items/${item.id}`, {
        show_in_recommendations: !item.show_in_recommendations,
      });
      setCategories(groups => groups.map(group => ({ ...group,
        items: group.items.map(dish => dish.id === item.id ? { ...dish, ...updated } : dish),
      })));
    } catch (error) {
      appAlert(ui(error.message || 'Tanlovni saqlab bo‘lmadi'));
    } finally {
      setSavingRecommendationId(null);
    }
  };

  const handleDeleteCategory = async (catId, catName) => {
    if (!await appConfirm(ui("\"{0}\" kategoriyasini o'chirishni xohlaysizmi? Ichidagi barcha taomlar ham o'chiriladi!", catName))) return;
    try {
      await api.delete(`/menu/categories/${catId}`);
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Kategoriyani o\'chirishda xatolik')));
    }
  };

  // ─── DISH (MENU ITEM) MANAGEMENT ────────────────────────────────
  const handleOpenAddDish = (defaultCatId = null) => {
    setEditingDish(null);
    setDishName('');
    setDishTranslations({});
    setDishNameCyrillic('');
    setDishPrice('');
    setDishCategory(defaultCatId ? defaultCatId.toString() : (categories[0]?.id?.toString() || ''));
    setDishKitchenStation('hot_kitchen');
    setDishIsWeighted(false);
    setDishUnit('kg');
    setDishDescription('');
    setDishDescriptionCyrillic('');
    setDishPrepTime(15);
    setDishCalories('');
    setDishImageUrl('');
    setDishImageFile(null);
    setDishIsFeatured(false);
    setDishIsAvailable(true);
    setDishShowOnCustomerMenu(true);
    setDishShowInRecommendations(false);
    setShowDishModal(true);
  };

  const handleOpenEditDish = (dish) => {
    setEditingDish(dish);
    setDishName(dish.name || '');
    setDishTranslations(Object.fromEntries(['name_ru', 'name_en', 'description_ru', 'description_en'].map(key => [key, dish[key] || ''])));
    setDishNameCyrillic(dish.name_cyrillic || '');
    setDishPrice(dish.price ? dish.price.toString() : '');
    setDishCategory(dish.category_id ? dish.category_id.toString() : '');
    setDishKitchenStation(dish.kitchen_station || 'hot_kitchen');
    setDishIsWeighted(Boolean(dish.is_weighted));
    setDishUnit(dish.unit && dish.unit !== 'dona' ? dish.unit : 'kg');
    setDishDescription(dish.description || '');
    setDishDescriptionCyrillic(dish.description_cyrillic || '');
    setDishPrepTime(dish.prep_time_minutes || 15);
    setDishCalories(dish.calories ? dish.calories.toString() : '');
    setDishImageUrl(dish.image_url || '');
    setDishImageFile(null);
    setDishIsFeatured(Boolean(dish.is_featured));
    setDishIsAvailable(Boolean(dish.is_available));
    setDishShowOnCustomerMenu(dish.show_on_customer_menu !== false);
    setDishShowInRecommendations(dish.show_in_recommendations === true);
    setShowDishModal(true);
  };

  const handleSaveDish = async (e) => {
    e.preventDefault();
    if (!dishName.trim() || !dishPrice || !dishCategory) {
      appAlert(ui("Iltimos, taom nomi, narxi va kategoriyasini kiriting"));
      return;
    }

    setSavingDish(true);
    try {
      let savedDishId = null;

      if (editingDish) {
        // Update Dish
        const updated = await api.patch(`/menu/items/${editingDish.id}`, {
          ...dishTranslations,
          name: dishName.trim(),
          name_cyrillic: dishNameCyrillic.trim() || undefined,
          price: parseFloat(dishPrice),
          category_id: parseInt(dishCategory),
          kitchen_station: dishKitchenStation,
          is_weighted: dishIsWeighted,
          unit: dishIsWeighted ? dishUnit : 'dona',
          description: dishDescription.trim() || undefined,
          description_cyrillic: dishDescriptionCyrillic.trim() || undefined,
          prep_time_minutes: parseInt(dishPrepTime) || 15,
          calories: dishCalories ? parseInt(dishCalories) : undefined,
          image_url: dishImageUrl.trim() || undefined,
          is_featured: dishIsFeatured,
          is_available: dishIsAvailable,
          show_on_customer_menu: dishShowOnCustomerMenu,
          show_in_recommendations: dishShowInRecommendations,
        });
        savedDishId = updated.id;
      } else {
        // Create Dish
        const created = await api.post('/menu/items', {
          ...dishTranslations,
          name: dishName.trim(),
          name_cyrillic: dishNameCyrillic.trim() || undefined,
          price: parseFloat(dishPrice),
          category_id: parseInt(dishCategory),
          kitchen_station: dishKitchenStation,
          is_weighted: dishIsWeighted,
          unit: dishIsWeighted ? dishUnit : 'dona',
          description: dishDescription.trim() || undefined,
          description_cyrillic: dishDescriptionCyrillic.trim() || undefined,
          prep_time_minutes: parseInt(dishPrepTime) || 15,
          calories: dishCalories ? parseInt(dishCalories) : undefined,
          image_url: dishImageUrl.trim() || undefined,
          is_featured: dishIsFeatured,
          is_available: dishIsAvailable,
          show_on_customer_menu: dishShowOnCustomerMenu,
          show_in_recommendations: dishShowInRecommendations,
        });
        savedDishId = created.id;
      }

      // Rasm tanlangan bo'lsa yuklaymiz.
      // MUHIM: ilgari bu yerda javob tekshirilmasdi — rasm yuklanmasa ham
      // oyna yopilib ketardi va admin "tahrirlash ishlamadi" deb o'ylardi.
      if (dishImageFile && savedDishId) {
        const formData = new FormData();
        formData.append('file', dishImageFile);
        const token = localStorage.getItem('restaron_token');
        const res = await fetch(
          `${import.meta.env.VITE_API_URL || '/api/v1'}/menu/items/${savedDishId}/image`,
          {
            method: 'POST',
            headers: token ? { Authorization: `Bearer ${token}` } : {},
            body: formData,
          }
        );
        if (!res.ok) {
          let sabab = ui("Server {0} qaytardi", res.status);
          try {
            const data = await res.json();
            if (data?.detail) sabab = typeof data.detail === 'string' ? data.detail : sabab;
          } catch (_) {
            /* javob JSON emas — status kodining o'zi yetarli */
          }
          // Taom saqlandi, faqat rasm yuklanmadi — shuni aniq aytamiz.
          appAlert(
            (ui("Taom saqlandi, lekin RASM yuklanmadi.\n\n{0}\n\n", sabab) + ui(`Boshqa rasm tanlab, qaytadan saqlab ko'ring.`))
          );
          setDishImageFile(null);
          loadAll();
          return;
        }
      }

      setShowDishModal(false);
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Taomni saqlashda xatolik')));
    } finally {
      setSavingDish(false);
    }
  };

  const handleDeleteDish = async (dishId, dishName) => {
    if (!await appConfirm(ui("\"{0}\" taomini o'chirishni xohlaysizmi?", dishName))) return;
    try {
      await api.delete(`/menu/items/${dishId}`);
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Taomni o\'chirishda xatolik')));
    }
  };

  const handleToggleDishAvailability = async (dish) => {
    try {
      await api.patch(`/menu/items/${dish.id}/toggle-stop-list`);
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Xatolik')));
    }
  };

  // ─── STAFF MANAGEMENT ──────────────────────────────────────────
  const changeStaffActivity = async (person) => {
    const active = !person.is_active;
    const data = { is_active: active };
    if (active && person.released_username) {
      const name = await appPrompt(ui('Bu xodimning avvalgi logini boshqa odamga berilgan. Ishga qaytarish uchun yangi login kiriting.'));
      if (!name?.trim()) return;
      data.reactivation_username = name.trim();
    }
    setStaffActionLoading(person.id);
    try {
      const updated = await api.patch(`/users/${person.id}`, data);
      setStaff(previous => previous.map(s => s.id === updated.id ? updated : s));
      setStaffNotice({ type: 'success', message: `${updated.full_name} — ${staffStatuses[updated.employment_status]}.` });
    } catch (error) {
      setStaffNotice({ type: 'error', message: error.message || 'Xodim holatini o‘zgartirib bo‘lmadi.' });
    } finally {
      setStaffActionLoading(null);
    }
  };

  const selectLoginForNewStaff = person => {
    setLoginOwner(person);
    setNewStaffUsername(person.username);
    setNewStaffFullName('');
    setNewStaffPassword('');
    setNewStaffRole('waiter');
    newStaffNameRef.current?.focus();
  };

  const handleCreateStaff = async (e) => {
    e.preventDefault();
    if (!newStaffUsername || !newStaffPassword) return;
    try {
      await api.post('/users/', {
        username: newStaffUsername.trim(),
        reuse_dismissed_user_id: loginOwner?.id,
        full_name: newStaffFullName.trim() || newStaffUsername.trim(),
        password: newStaffPassword,
        role: newStaffRole,
        restaurant_id: restaurantId,
      });
      setNewStaffUsername('');
      setNewStaffFullName('');
      setNewStaffPassword('');
      setLoginOwner(null);
      setStaffStatus('active');
      setStaffNotice({ type: 'success', message: 'Yangi xodim qo‘shildi.' });
      loadAll();
    } catch (err) {
      appAlert((ui(err.message) || ui('Xatolik')));
    }
  };

  // Toggle theme selection
  const handleToggleThemeSelection = async (slug) => {
    const next = activeThemes.includes(slug)
      ? activeThemes.filter(value => value !== slug)
      : [...activeThemes.slice(0, 1), slug];
    if (!next.length) return;
    try { await api.patch(`/restaurants/${restaurantId}/settings`, { active_themes: next }); setActiveThemes(next); }
    catch (err) { appAlert(ui(err.message)); }
  };

  return (
    <ReportPeriodProvider active={isReportTab(tab)}><div className="staff-frame">
      <StaffRail tab={tab} onNavigate={next => {
        const navigate = () => {
          if (next === 'pos') setReturnToTablesToken(value => value + 1);
          setTab(next);
        };
        if (tab === 'pos' && next !== 'pos' && posLeaveGuardRef.current) posLeaveGuardRef.current(navigate);
        else navigate();
      }} role={user?.role} onRefresh={loadAll} />
      <div ref={panelRef} className={`admin-shell mx-auto px-2 sm:px-4 animate-fade-in ${tab === 'tables' ? 'tables-admin-shell ' : ''}${tab === 'pos' ? 'w-full h-full min-h-0 flex flex-col gap-1 py-1' : isReportTab(tab) ? 'admin-reports-shell w-full h-full min-h-0 flex flex-col gap-3 py-2 overflow-hidden' : 'w-full py-2 pb-24 space-y-4'}`}>
      {/* Connection details belong with restaurant configuration. */}
      {tab === 'settings' && lanInfo && (
        <details className="admin-connection-details"><summary>{ui("Ulanish manzili")}</summary>
        <div className={`p-3.5 rounded-2xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs font-semibold shadow-lg ${
          lanInfo.mode === 'internet'
            ? 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'
            : 'bg-blue-500/10 border-blue-500/30 text-blue-300'
        }`}>
          <div className="flex items-center gap-2.5">
            <div className={`w-2 h-2 rounded-full animate-pulse ${lanInfo.mode === 'internet' ? 'bg-emerald-400' : 'bg-blue-400'}`} />
            {lanInfo.mode === 'internet' ? (
              <span>
                🌐 <strong>{ui("Internet manzili sozlangan")}</strong>
              </span>
            ) : (
              <span>
                📡 <strong>{ui("Lokal Wi-Fi rejimi")}</strong> {ui("— Faqat bir xil tarmoqda ishlaydi")}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <code className="px-2.5 py-1 rounded-lg bg-black/40 font-mono text-white text-[11px] break-all">
              {lanInfo.public_url || lanInfo.local_url || qrBaseUrl}
            </code>
            <button
              onClick={() => {
                const urlToCopy = lanInfo.public_url || lanInfo.local_url || qrBaseUrl;
                navigator.clipboard.writeText(urlToCopy);
                appAlert(ui('URL nusxalandi! Ofitsianlarga yuboring.'));
              }}
              className={`px-3 py-1.5 rounded-xl font-bold whitespace-nowrap transition-all active:scale-95 ${
                lanInfo.mode === 'internet'
                  ? 'bg-emerald-500 hover:bg-emerald-400 text-black'
                  : 'bg-blue-500 hover:bg-blue-400 text-white'
              }`}
            >
              {ui("📋 Nusxalash")}
            </button>
            {lanInfo.mode !== 'internet' && (
              <span className="text-amber-400 text-[10px]">
                {ui("⚠ Internet uchun RESTARON_ISHGA_TUSHIR.bat ni ishga tushiring")}
              </span>
            )}
            <button type="button" disabled={internetCheck.pending} onClick={checkServerInternet}
              className="min-h-[44px] rounded-xl border border-theme-border px-3 disabled:opacity-60">
              {ui('Server internetini tekshirish')}
            </button>
            {(internetCheck.pending || internetCheck.message) && <span role="status">
              {ui(internetCheck.pending ? 'Tekshirilmoqda...' : internetCheck.message)}
            </span>}
          </div>
        </div>
        </details>
      )}


      <div className={`admin-work-area ${isManagementTab(tab) ? 'with-sections' : aliposReports ? 'apr-area' : isReportTab(tab) ? 'with-report-sections' : ''}`}>
        {aliposReports ? <AliposReportNav role={user?.role} tab={tab} onTab={setTab} reports={reports} />
          : <AdminSectionNavigation tab={tab} onNavigate={setTab} role={user?.role} />}
        <section className="admin-page-content" aria-label={ui("Tanlangan bo‘lim")}>
        {isReportTab(tab) && !['receipts','debts'].includes(tab) && !aliposHome && !(reports.enabled && tab === 'kitchen_cancellations') && <ReportPeriodBar overview={tab === 'overview'} />}
      {tab === 'kitchen_cancellations' && user?.role !== 'cashier' && (reports.enabled
        ? <KitchenCancellationsReport restaurantId={restaurantId} reports={reports} />
        : <KitchenCancellationsTab restaurantId={restaurantId} />)}
      {/* TAB 1: OVERVIEW */}
      {tab === 'overview' && (
        <div className="space-y-6">
          {!reports.enabled && <ReportOverview restaurantId={restaurantId} canSave={user?.role === 'admin'} />}
          {/* Active Guest Verification Alerts (Ofitsiant/Admin tasdiqlashi kerak) */}
          {tables.filter(t => !t.is_unlocked && t.current_pin).length > 0 && (
            <div className="p-3 sm:p-5 rounded-2xl sm:rounded-3xl bg-amber-500/15 border-2 border-amber-500/50 shadow-xl shadow-amber-500/10 space-y-3 animate-fade-in w-full overflow-x-hidden">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-amber-300 font-bold text-xs sm:text-sm">
                  <Sparkles className="w-5 h-5 text-amber-400 animate-bounce-subtle shrink-0" />
                  <span>{ui("Yangi mehmonlar (")}{tables.filter(t => !t.is_unlocked && t.current_pin).length} {ui("ta stol tasdiqlashni kutmoqda!)")}</span>
                </div>
                <span className="text-[10px] sm:text-[11px] uppercase font-extrabold px-2.5 py-1 rounded-full bg-amber-500 text-black w-fit">
                  {ui("Stolga borish lozim")}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-1">
                {tables.filter(t => !t.is_unlocked && t.current_pin).map((t) => (
                  <div
                    key={t.id}
                    className="p-3.5 sm:p-4 rounded-2xl bg-black/40 border border-amber-500/40 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs shadow-md"
                  >
                    <div>
                      <div className="font-extrabold text-white text-sm">
                        {ui("Stol #")}{t.number} {t.room ? `(${t.room})` : ''}
                      </div>
                      <div className="text-amber-300 font-mono font-black text-base mt-0.5">
                        {ui("Kodi:")} {t.current_pin}
                      </div>
                    </div>
                    <button
                      onClick={() => handleUnlockTable(t.id)}
                      className="w-full sm:w-auto min-h-[44px] px-4 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-black font-extrabold text-xs sm:text-sm shadow-md active:scale-95 transition-all flex items-center justify-center gap-1.5 shrink-0"
                    >
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      <span>{ui("✅ Tasdiqlash")}</span>
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Active Waiter Calls Alert if any */}
          {waiterCalls.length > 0 && (
            <div className="p-5 rounded-3xl bg-amber-500/15 border-2 border-amber-500/50 shadow-xl shadow-amber-500/10 space-y-3 animate-fade-in">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-amber-300 font-bold text-sm">
                  <BellRing className="w-5 h-5 animate-bounce-subtle" />
                  <span>{ui("Ofitsiant chaqiruvlari (")}{waiterCalls.length} {ui("ta stol kutmoqda!)")}</span>
                </div>
                <span className="text-[11px] uppercase font-extrabold px-2.5 py-0.5 rounded-full bg-amber-500 text-black">
                  {ui("Tezkor javob kerak")}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-1">
                {waiterCalls.map((call) => (
                  <div
                    key={call.id}
                    className="p-3.5 rounded-2xl bg-black/40 border border-amber-500/40 flex items-center justify-between gap-3 text-xs"
                  >
                    <div>
                      <div className="font-extrabold text-white text-sm">
                        {ui("Stol #")}{call.table_number || call.table_id} {call.room ? `(${call.room})` : ''}
                      </div>
                      <div className="text-amber-200/90 text-[11px] truncate max-w-[180px]">
                        "{call.note || ui('Ofitsiant chaqirildi')}"
                      </div>
                    </div>
                    <button
                      onClick={() => handleResolveCall(call.id)}
                      className="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-black font-bold text-xs whitespace-nowrap shadow-sm active:scale-95 transition-all"
                    >
                      {ui("Bajarildi")}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

        </div>
      )}

      {/* TAB 2: MENU & DISHES MANAGER */}
      {/* ─── Zakas olish: ofitsiant paneli admin uchun ────────────
          Butun POS shu yerga qo'yiladi — admin stolni tanlab, taom
          qo'shib, oshxonaga yuboradi. Kod takrorlanmaydi: ayni bir
          komponent ishlatiladi, shuning uchun ofitsiant panelidagi
          barcha imkoniyatlar (zonalar, baliq narxi, begunok) bir xil
          ishlaydi. */}
      {tab === 'pos' && (
        <div className="admin-pos-workspace w-full shrink-0 overflow-hidden">
          <React.Suspense fallback={<div className="p-12 text-center text-theme-muted"><div className="w-8 h-8 border-3 border-amber-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />{ui("POS yuklanmoqda...")}</div>}>
            <POSView showModeSwitch={true} canCheckout={true} restaurantId={restaurantId} returnToTablesToken={returnToTablesToken} leaveGuardRef={posLeaveGuardRef} />
          </React.Suspense>
        </div>
      )}


      {tab === 'menu' && (
        <div className="space-y-6">
          {/* Top Actions: Add Category & Add Dish */}
          <div className="p-5 rounded-3xl glass-card border border-theme-border bg-theme-surface/80 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-base font-extrabold text-white">{ui("Menyu va Kategoriyalar Boshqaruvi")}</h3>
              <p className="text-xs text-theme-muted mt-0.5">
                {ui("Taomlarni tahrirlang, yangi kategoriya oching va taom rasmlarini yuklang.")}
              </p>
            </div>

            <div className="flex items-center gap-2.5">
              <button
                onClick={handleOpenAddCategory}
                className="px-4 py-2.5 rounded-2xl bg-white/10 hover:bg-white/20 border border-white/15 text-white text-xs font-bold flex items-center gap-2 transition-all"
              >
                <Layers className="w-4 h-4 text-theme-primary" />
                <span>{ui("+ Yangi Kategoriya")}</span>
              </button>

              <button
                onClick={() => handleOpenAddDish()}
                className="px-4 py-2.5 rounded-2xl bg-theme-primary hover:bg-theme-primary-hover text-white text-xs font-bold shadow-glow flex items-center gap-2 transition-all"
              >
                <Plus className="w-4 h-4" />
                <span>{ui("+ Yangi Taom")}</span>
              </button>
            </div>
          </div>

          {/* Categories & Dishes List */}
          <div className="space-y-6">
            {categories.length === 0 ? (
              <div className="p-12 text-center rounded-3xl glass-card border border-theme-border text-theme-muted">
                <UtensilsCrossed className="w-12 h-12 mx-auto mb-3 opacity-30 text-theme-primary" />
                <p className="text-base font-semibold text-white">{ui("Menyuda kategoriyalar mavjud emas")}</p>
                <p className="text-xs mt-1">{ui("Yangi kategoriya qo'shish orqali boshlang.")}</p>
                <button
                  onClick={handleOpenAddCategory}
                  className="mt-4 px-4 py-2 rounded-xl bg-theme-primary text-white text-xs font-bold"
                >
                  {ui("+ Kategoriya yaratish")}
                </button>
              </div>
            ) : (
              categories.map((cat) => (
                <div
                  key={cat.id}
                  className="p-5 sm:p-6 rounded-3xl glass-card border border-theme-border bg-theme-surface/75 space-y-4 shadow-lg"
                >
                  {/* Category Header */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-theme-border/60">
                    <div className="flex items-center gap-3">
                      <span className="text-2xl p-2 rounded-xl bg-black/30 border border-theme-border/60">{cat.icon || '🍽️'}</span>
                      <div>
                        <h4 className="font-extrabold text-lg text-white flex items-center gap-2">
                          <span>{getCategoryName(cat)}</span>
                          <span className="text-xs text-theme-muted font-normal">
                            ({cat.items?.length || 0} {ui("ta taom)")}
                          </span>
                        </h4>
                        {(cat.name_ru || cat.name_en) && (
                          <div className="text-[11px] text-theme-muted">
                            {cat.name_ru && <span>RU: {cat.name_ru} </span>}
                            {cat.name_en && <span>• EN: {cat.name_en}</span>}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleOpenAddDish(cat.id)}
                        className="px-3 py-1.5 rounded-xl bg-theme-primary/15 hover:bg-theme-primary/25 border border-theme-primary/30 text-theme-primary text-xs font-semibold flex items-center gap-1.5 transition-all"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        <span>{ui("Taom qo'shish")}</span>
                      </button>

                      <button
                        aria-label={ui("Mijoz menyusida kategoriya: {0}", getCategoryName(cat))}
                        aria-pressed={cat.show_on_landing !== false}
                        onClick={() => handleToggleLanding(cat)}
                        title={
                          cat.show_on_landing !== false
                            ? ui("Mijoz menyusida KO'RINADI — yashirish uchun bosing")
                            : ui('Mijoz menyusida yashirilgan — ko\'rsatish uchun bosing')
                        }
                        className={`px-2.5 py-1.5 rounded-xl text-[11px] font-bold border transition-all flex items-center gap-1 ${
                          cat.show_on_landing !== false
                            ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/25'
                            : 'bg-zinc-700/30 border-zinc-600/50 text-zinc-400 hover:bg-zinc-700/50'
                        }`}
                      >
                        <span>{cat.show_on_landing !== false ? '👁' : '🚫'}</span>
                        <span className="hidden sm:inline">
                          {cat.show_on_landing !== false
                            ? ui('Mijoz menyusida')
                            : ui('Mijoz menyusida yo‘q')}
                        </span>
                      </button>

                      <button
                        onClick={() => handleOpenEditCategory(cat)}
                        title={ui("Kategoriyani tahrirlash")}
                        className="p-2 rounded-xl bg-white/5 hover:bg-white/10 text-theme-muted hover:text-white border border-theme-border transition-colors"
                      >
                        <Edit2 className="w-3.5 h-3.5" />
                      </button>

                      <button
                        onClick={() => handleDeleteCategory(cat.id, cat.name)}
                        title={ui("Kategoriyani o'chirish")}
                        className="p-2 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/20 transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Dishes in Category */}
                  {(!cat.items || cat.items.length === 0) ? (
                    <div className="py-6 text-center text-xs text-theme-muted border border-dashed border-theme-border/60 rounded-2xl">
                      {ui("Bu kategoriyada hali taomlar yo'q. \"Taom qo'shish\" tugmasini bosing.")}
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                      {cat.items.map((item) => {
                        const imgSrc = item.image_url;
                        return (
                          <div
                            key={item.id}
                            data-menu-item-id={item.id}
                            className={`p-4 rounded-2xl border transition-all flex flex-col justify-between gap-3 ${
                              item.is_available
                                ? 'border-theme-border/70 bg-black/25 hover:border-theme-primary/50'
                                : 'border-red-500/30 bg-red-500/5 opacity-75'
                            }`}
                          >
                            <div className="space-y-2.5">
                              {/* Top row with Image and Info */}
                              <div className="flex items-start gap-3">
                                {imgSrc ? (
                                  <img
                                    src={imgSrc}
                                    alt={getDishName(item)}
                                    loading="lazy"
                                    decoding="async"
                                    className="w-16 h-16 rounded-xl object-cover border border-theme-border shrink-0 shadow"
                                    onError={(e) => { e.currentTarget.style.display = 'none'; }}
                                  />
                                ) : (
                                  <div className="w-16 h-16 rounded-xl bg-white/5 border border-theme-border flex items-center justify-center text-theme-muted shrink-0">
                                    <UtensilsCrossed className="w-6 h-6 opacity-40" />
                                  </div>
                                )}

                                <div className="flex-1 min-w-0">
                                  <div className="flex items-center justify-between gap-1">
                                    <h5 className="font-bold text-sm text-white truncate">
                                      {getDishName(item)}
                                    </h5>
                                    {item.is_featured && (
                                      <span className="text-[9px] font-black uppercase px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                                        🔥
                                      </span>
                                    )}
                                  </div>

                                  <div className="text-xs text-theme-primary font-bold mt-0.5">
                                    {(item.price || 0).toLocaleString()} {ui("so'm")}
                                  </div>

                                  {/* Printer Station badge & quick switcher */}
                                  <div className="mt-1.5 flex items-center gap-1">
                                    <select
                                      value={item.kitchen_station || 'hot_kitchen'}
                                      onChange={async (e) => {
                                        const newStation = e.target.value;
                                        try {
                                          await api.patch(`/menu/items/${item.id}`, { kitchen_station: newStation });
                                          loadAll();
                                        } catch (err) {
                                          appAlert((ui(err.message) || ui('Xatolik')));
                                        }
                                      }}
                                      className={`text-[10px] font-bold px-2 py-0.5 rounded-lg border cursor-pointer outline-none transition-all ${
                                        item.kitchen_station === 'cold_kitchen'
                                          ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40 hover:bg-cyan-500/30'
                                          : item.kitchen_station === 'customer_only'
                                          ? 'bg-purple-500/20 text-purple-300 border-purple-500/40 hover:bg-purple-500/30'
                                          : item.kitchen_station === 'all_kitchens'
                                          ? 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40 hover:bg-indigo-500/30'
                                          : 'bg-amber-500/20 text-amber-300 border-amber-500/40 hover:bg-amber-500/30'
                                      }`}
                                      title={ui("Printerni o'zgartirish")}
                                    >
                                      <option value="hot_kitchen" className="bg-slate-900 text-white">{ui("🫕 1-Oshxona (Qozon)")}</option>
                                      <option value="cold_kitchen" className="bg-slate-900 text-white">{ui("🐟 2-Oshxona (Baliq/Somsa)")}</option>
                                      <option value="bar" className="bg-slate-900 text-white">{ui("🥤 Bar (Ichimliklar)")}</option>
                                      <option value="customer_only" className="bg-slate-900 text-white">{ui("🧾 Kassa (USB printer)")}</option>
                                      <option value="all_kitchens" className="bg-slate-900 text-white">{ui("📢 Har 2 Oshxona")}</option>
                                    </select>
                                  </div>

                                  <div className="text-[10px] text-theme-muted flex items-center gap-2 mt-1">
                                    {item.prep_time_minutes && (
                                      <span className="flex items-center gap-0.5">
                                        <Clock className="w-2.5 h-2.5 text-theme-primary" />
                                        {item.prep_time_minutes}{ui("m")}
                                      </span>
                                    )}
                                    {item.calories && (
                                      <span className="flex items-center gap-0.5">
                                        <Flame className="w-2.5 h-2.5 text-orange-400" />
                                        {item.calories} {ui("kcal")}
                                      </span>
                                    )}
                                  </div>
                                </div>
                              </div>

                              {item.description && (
                                <p className="text-[11px] text-theme-muted line-clamp-2 leading-relaxed">
                                  {item.description}
                                </p>
                              )}
                            </div>

                            {/* Actions row */}
                            <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-theme-border/50 text-xs">
                              <button
                                onClick={() => handleToggleDishAvailability(item)}
                                className={`px-2.5 py-1 rounded-lg text-[10px] font-bold transition-all flex items-center gap-1 ${
                                  !item.is_stop_list && item.is_available
                                    ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/25'
                                    : 'bg-red-500/20 text-red-300 border border-red-500/40 hover:bg-red-500/30 shadow-sm'
                                }`}
                                title={ui("1 bosishda Stop-Listga kiritish yoki chiqarish")}
                              >
                                <span>{!item.is_stop_list && item.is_available ? ui('✅ Mavjud') : ui('⛔ Stop-List (Tugagan)')}</span>
                              </button>

                              <button type="button"
                                aria-label={ui("Mijoz menyusida taom: {0}", getDishName(item))}
                                aria-pressed={item.show_on_customer_menu !== false}
                                onClick={() => handleToggleCustomerMenu(item)}
                                className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border ${item.show_on_customer_menu !== false ? 'bg-cyan-500/15 text-cyan-200 border-cyan-500/30' : 'bg-slate-700 text-slate-300 border-slate-600'}`}
                              >{item.show_on_customer_menu !== false ? ui('Mijoz menyusida') : ui('Mijoz menyusida yo‘q')}</button>
                              <button type="button" disabled={savingRecommendationId !== null}
                                aria-label={ui('Tavsiya etamizga qo‘shish: {0}', getDishName(item))}
                                aria-pressed={item.show_in_recommendations === true}
                                title={ui('Faqat mijoz menyusidagi “Tavsiya etamiz” kategoriyasi uchun')}
                                onClick={() => handleToggleRecommendation(item)}
                                className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border disabled:opacity-50 ${item.show_in_recommendations ? 'bg-amber-500/15 text-amber-300 border-amber-500/40' : 'text-theme-muted border-theme-border'}`}
                              >{item.show_in_recommendations ? '✓ ' : '+ '}{ui('Tavsiya etamiz')}</button>
                              <div className="flex items-center gap-1.5">
                                <button
                                  onClick={() => handleOpenEditDish(item)}
                                  className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-theme-muted hover:text-white border border-theme-border transition-colors"
                                  title={ui("Taomni tahrirlash")}
                                >
                                  <Edit2 className="w-3.5 h-3.5" />
                                </button>

                                <button
                                  onClick={() => handleDeleteDish(item.id, item.name)}
                                  className="p-1.5 rounded-lg bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/20 transition-colors"
                                  title={ui("Taomni o'chirish")}
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Compact table directory: fetch accounts only when a table is opened. */}
      {tab === 'tables' && <TablesTab
        tables={tables} zones={zones} restaurantId={restaurantId}
        loading={loading} error={tablesError}
        qrBaseUrl={qrBaseUrl} lanInfo={lanInfo} ordersRevision={recentOrders}
        onQrBaseUrlChange={value => { localStorage.setItem('restaron_qr_base_url', value); setQrBaseUrl(value); }}
        onRefresh={reloadTables} onCheckout={handleOpenCheckout}
        onPrintBill={handleDirectPrintBill}
        onBook={table => { setSelectedBookingTable(table); setBookingModalOpen(true); }}
      />}

      {/* TAB 4: STAFF (ACCOUNTS) */}
      {tab === 'staff' && (
        <div className="space-y-6">
          {/* Add Staff Form */}
          <form
            onSubmit={handleCreateStaff}
            className="p-5 sm:p-6 rounded-3xl glass-card border border-theme-border bg-theme-surface/80 space-y-4 shadow-lg"
          >
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Plus className="w-4 h-4 text-theme-primary" />
              <span>{ui("Yangi xodim akkaunti")}</span>
            </h3>
            {loginOwner && <p className="text-sm text-theme-muted">
              @{loginOwner.username} {ui("yangi xodimga beriladi.")} {loginOwner.full_name}{ui("ning hisoblari o‘zida saqlanadi.")}
              <button type="button" onClick={() => { setLoginOwner(null); setNewStaffUsername(''); }} className="ml-2 underline">{ui("Bekor qilish")}</button>
            </p>}

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <input
                type="text"
                placeholder={ui("Login (username)")}
                value={newStaffUsername}
                onChange={(e) => setNewStaffUsername(e.target.value)}
                readOnly={Boolean(loginOwner)}
                className="px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                required
              />
              <input
                type="text"
                placeholder={ui("To'liq ismi")}
                ref={newStaffNameRef}
                value={newStaffFullName}
                onChange={(e) => setNewStaffFullName(e.target.value)}
                className="px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                required
              />
              <input
                type="password"
                placeholder={ui("Parol")}
                value={newStaffPassword}
                onChange={(e) => setNewStaffPassword(e.target.value)}
                className="px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                required
              />
              <select
                value={newStaffRole}
                onChange={(e) => setNewStaffRole(e.target.value)}
                className="px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white focus:outline-none focus:border-theme-primary"
              >
                <option value="waiter">{ui("Ofitsiant")}</option>
                <option value="chef">{ui("Oshpaz")}</option>
                <option value="cashier">{ui("Kassir")}</option>
                {user?.role === 'developer' && <option value="admin">{ui("Admin")}</option>}
              </select>
            </div>

            <button
              type="submit"
              className="py-2.5 px-6 rounded-xl bg-theme-primary hover:bg-theme-primary-hover text-white text-xs font-bold shadow-glow"
            >
              {ui("Akkaunt yaratish")}
            </button>
          </form>

          <div className="space-y-3">
            <StaffStatusFilter value={staffStatus} onChange={setStaffStatus} />
            {staffNotice && <p role={staffNotice.type === 'error' ? 'alert' : 'status'} className={`rounded-xl border px-4 py-3 text-sm ${staffNotice.type === 'error' ? 'bg-red-950/40 border-red-700 text-red-200' : 'bg-emerald-950/40 border-emerald-700 text-emerald-200'}`}>{ui(staffNotice.message)}</p>}
          </div>
          {/* Staff List */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {visibleStaff.map((s) => (
              <div
                key={s.id}
                data-testid={`staff-card-${s.id}`}
                className={`p-5 rounded-3xl glass-card border transition-all flex flex-col justify-between gap-4 shadow-md ${
                  s.is_active ? 'border-theme-border bg-theme-surface/75' : 'border-red-500/30 bg-red-950/10 opacity-75'
                }`}
              >
                <div className="flex items-start justify-between">
                  <div>
                    <h4 className="font-bold text-sm text-white">{s.full_name || s.username}</h4>
                    <div className="text-xs text-theme-muted font-mono">{s.released_username ? ui("Avvalgi login @{0}", s.released_username) : `@${s.username}`}</div>
                    <span className="inline-block mt-2 text-[10px] uppercase font-extrabold px-2.5 py-0.5 rounded-full bg-theme-primary/20 text-theme-primary">
                      {s.role === 'waiter' ? ui('Ofitsiant') : s.role === 'chef' ? ui('Oshpaz') : s.role}
                    </span>
                  </div>

                  <div className="text-right text-xs">
                    <span className={`w-2 h-2 rounded-full inline-block mr-1.5 ${s.is_active ? 'bg-emerald-400' : 'bg-red-400'}`} />
                    <span className="text-theme-muted font-medium">{ui(staffStatuses[s.employment_status])}</span>
                  </div>
                </div>

                <div className="pt-3 border-t border-theme-border/60 flex flex-wrap items-center gap-2">
                  {s.id === user?.id ? <span className="text-sm text-theme-muted">{ui("Bu sizning hisobingiz")}</span> : <>
                    <button type="button" onClick={() => changeStaffActivity(s)} disabled={staffActionLoading !== null} className="min-h-[48px] px-4 rounded-xl border border-theme-border font-bold text-sm">
                      {s.is_active ? ui('Vaqtincha nofaol qilish') : s.employment_status === 'dismissed' ? ui('Ishga qaytarish') : ui('Faollashtirish')}
                    </button>
                    {s.employment_status !== 'dismissed' && <button type="button" onClick={() => handleDeleteStaff(s.id)} disabled={staffActionLoading !== null} className="min-h-[48px] px-4 rounded-xl bg-red-500/10 border border-red-500/40 text-red-300 font-bold text-sm flex items-center gap-2 disabled:opacity-50"><UserMinus size={18} />{ui("Bo‘shatish")}</button>}
                    {s.employment_status === 'dismissed' && !s.released_username && <button type="button" onClick={() => selectLoginForNewStaff(s)} className="min-h-[48px] text-sm underline">{ui("Loginni yangi xodimga berish")}</button>}
                    {s.employment_status !== 'dismissed' && <button type="button" onClick={() => setStaffCredentials(s)} disabled={staffActionLoading !== null} className="min-h-[48px] px-4 rounded-xl border border-theme-border font-bold text-sm">{ui("Login va parol")}</button>}
                    {s.employment_status === 'dismissed' && ['waiter', 'chef', 'cashier'].includes(s.role) && <button type="button" onClick={() => handleDeleteStaff(s.id, true)} disabled={staffActionLoading !== null} className="min-h-[48px] px-4 rounded-xl border border-red-500/40 text-red-300 font-bold text-sm">{ui("Butunlay o‘chirish")}</button>}
                  </>}
                </div>
              </div>
            ))}
          </div>
          {visibleStaff.length === 0 && <p className="py-8 text-center text-theme-muted">{ui("Bu bo‘limda xodim yo‘q.")}</p>}
        </div>
      )}

      {/* TAB: THEMES (old 'settings' renamed to 'themes') */}
      {tab === 'themes' && (
        <div className="space-y-6">
          <div className="p-6 rounded-3xl glass-card border border-theme-border bg-theme-surface/75 space-y-4 shadow-lg">
            <div>
              <h3 className="text-base font-bold text-white">
                {ui("🎨 Dizayn Temalari (Mijozlar uchun 2 ta tanlash)")}
              </h3>
              <p className="text-xs text-theme-muted mt-1">
                {ui("Admin 6 ta temadan istalgan 2 tasini belgilaydi. Mijoz QR menyuga kirganda o'sha 2 tadan xohlaganini tanlashi mumkin bo'ladi.")}
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 pt-2">
              {allThemes.map((t) => {
                const isPicked = activeThemes.includes(t.slug);
                return (
                  <button
                    key={t.slug}
                    onClick={() => handleToggleThemeSelection(t.slug)}
                    className={`p-4 rounded-2xl border text-left flex items-center justify-between transition-all ${
                      isPicked
                        ? 'border-theme-primary bg-theme-primary/10 shadow-glow'
                        : 'border-theme-border/60 bg-black/20 hover:border-theme-primary/40'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div
                        className="w-8 h-8 rounded-full flex items-center justify-center text-sm shadow-inner"
                        style={{ backgroundColor: t.bg, border: `2px solid ${t.primary}` }}
                      >
                        {t.icon}
                      </div>
                      <div>
                        <div className="text-xs font-bold text-white">{ui(t.name)}</div>
                        <div className="text-[10px] text-theme-muted">{ui("Rang:")} {t.primary}</div>
                      </div>
                    </div>

                    <div
                      className={`w-6 h-6 rounded-full flex items-center justify-center text-xs ${
                        isPicked
                          ? 'bg-theme-primary text-white font-bold'
                          : 'border border-theme-border text-transparent'
                      }`}
                    >
                      <Check className="w-3.5 h-3.5" />
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* TAB: RESTAURANT SETTINGS (Kassa, Xprinter, SMS, Telegram) */}
      {tab === 'settings' && (
        <RestaurantSettingsTab restaurantId={restaurantId} />
      )}

      {/* TAB: DEBTS / NASIYA DAFTARI */}
      {tab === 'debts' && (
        <DebtsTab restaurantId={restaurantId} />
      )}

      {/* TAB: RECEIPTS ARCHIVE */}
      {tab === 'receipts' && user?.role === 'admin' && (
        <ReceiptsArchiveTab restaurantId={restaurantId} />
      )}

      {/* TAB: PAYMENTS REPORT (Отчет по оплатам) */}
      {tab === 'payments' && !reports.enabled && (
        <PaymentsReportTab restaurantId={restaurantId} canViewArchive={user?.role === 'admin'} />
      )}

      {/* AliPoster reports take the place of «Xulosa» and «To‘lovlar»; the guest alerts above stay. */}
      {aliposHome && (
        <AliposReportPage restaurantId={restaurantId} role={user?.role} reports={reports} />
      )}

      {/* TAB: WAITER KPI */}
      {tab === 'waiter_kpi' && (
        <WaiterKpiTab restaurantId={restaurantId} />
      )}

        </section>
      </div>

      {/* ─── MODAL: CATEGORY CREATE / EDIT ───────────────────────────── */}
      {showCategoryModal && createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div role="dialog" aria-modal="true" aria-labelledby="category-editor-title" ref={categoryDialogRef} className="relative flex flex-col max-h-[calc(100dvh-2rem)] overflow-hidden w-full max-w-md rounded-3xl glass-card border border-theme-border bg-theme-surface p-3 sm:p-5 gap-3 shadow-2xl">
            <button aria-label={ui("Yopish")} data-dialog-autofocus
              onClick={() => setShowCategoryModal(false)}
              className="absolute top-4 right-4 p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors"
            >
              <X className="w-4 h-4" />
            </button>

            <h3 id="category-editor-title" className="shrink-0 pr-10 text-lg font-bold text-white flex items-center gap-2">
              <Layers className="w-5 h-5 text-theme-primary" />
              <span>{editingCategory ? ui('Kategoriyani Tahrirlash') : ui('Yangi Kategoriya Qo\'shish')}</span>
            </h3>

            <form onSubmit={handleSaveCategory} className="flex min-h-0 flex-col gap-2">
              <div className="min-h-0 overflow-y-auto overscroll-contain space-y-3.5 px-1">
              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Kategoriya Nomi (O'zbekcha): *")}
                </label>
                <input
                  type="text"
                  value={categoryName}
                  onChange={(e) => setCategoryName(e.target.value)}
                  placeholder={ui("masalan: Asosiy taomlar")}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  required
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Emoji / Ikonka:")}
                </label>
                <input
                  type="text"
                  value={categoryIcon}
                  onChange={(e) => setCategoryIcon(e.target.value)}
                  placeholder={ui("masalan: 🍖 yoki 🥗 yoki 🥤")}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-theme-muted mb-1">
                  {ui("Ўзбекча (Кирилл алифбосида):")}
                </label>
                <input
                  type="text"
                  value={categoryNameCyrillic}
                  onChange={(e) => setCategoryNameCyrillic(e.target.value)}
                  placeholder={ui("masalan: Иссиқ таомлар")}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                />
              </div>

              {/* Bosh sahifada ko'rsatish — sukut bo'yicha YO'Q */}
              <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/30">
                <label className="flex items-start gap-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={categoryShowOnLanding}
                    onChange={(e) => setCategoryShowOnLanding(e.target.checked)}
                    className="mt-0.5 w-4 h-4 accent-emerald-500 shrink-0"
                  />
                  <span>
                    <span className="block text-xs font-bold text-emerald-300">
                      {ui("👁 Mijoz menyusida ko‘rsatilsin")}
                    </span>
                    <span className="block text-[10px] text-theme-muted mt-0.5">
                      {ui("Bosh sahifa va QR orqali ochilgan mijoz menyusiga tegishli. Belgilanmagan kategoriya faqat xodimlar menyusida ko‘rinadi.")}
                    </span>
                  </span>
                </label>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Ruscha nomi (ixtiyoriy):")}
                  </label>
                  <input
                    type="text"
                    value={categoryNameRu}
                    onChange={(e) => setCategoryNameRu(e.target.value)}
                    placeholder={ui("Основные блюда")}
                    className="w-full px-3 py-2 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Inglizcha nomi (ixtiyoriy):")}
                  </label>
                  <input
                    type="text"
                    value={categoryNameEn}
                    onChange={(e) => setCategoryNameEn(e.target.value)}
                    placeholder="Main Dishes"
                    className="w-full px-3 py-2 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />
                </div>
              </div>

              </div>
              <div className="shrink-0 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCategoryModal(false)}
                  className="px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 text-theme-muted hover:text-white text-xs font-semibold"
                >
                  {ui("Bekor qilish")}
                </button>
                <button
                  type="submit"
                  className="px-5 py-2.5 rounded-xl bg-theme-primary hover:bg-theme-primary-hover text-white text-xs font-bold shadow-glow"
                >
                  {editingCategory ? ui('Saqlash') : ui('Qo\'shish')}
                </button>
              </div>
            </form>
          </div>
        </div>
      , document.body)}

      {/* ─── MODAL: DISH CREATE / EDIT ───────────────────────────── */}
      {showDishModal && createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div role="dialog" aria-modal="true" aria-labelledby="dish-editor-title" ref={dishDialogRef} className="relative flex flex-col max-h-[calc(100dvh-2rem)] overflow-hidden w-full max-w-lg rounded-3xl glass-card border border-theme-border bg-theme-surface p-3 sm:p-5 gap-3 shadow-2xl">
            <button aria-label={ui("Yopish")} data-dialog-autofocus
              onClick={() => setShowDishModal(false)}
              className="absolute top-4 right-4 p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors"
            >
              <X className="w-4 h-4" />
            </button>

            <h3 id="dish-editor-title" className="shrink-0 pr-10 text-lg font-bold text-white flex items-center gap-2">
              <UtensilsCrossed className="w-5 h-5 text-theme-primary" />
              <span>{editingDish ? ui('Taomni Tahrirlash') : ui('Yangi Taom Qo\'shish')}</span>
            </h3>

            <form onSubmit={handleSaveDish} className="min-h-0 flex flex-col gap-2">
              <div className="min-h-0 overflow-y-auto overscroll-contain grid grid-cols-1 sm:grid-cols-2 gap-3 px-1">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Taom Nomi: *")}
                  </label>
                  <input
                    type="text"
                    value={dishName}
                    onChange={(e) => setDishName(e.target.value)}
                    placeholder={ui("masalan: Qozon Kabob")}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                    required
                  />
                </div>

                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Taom Nomi (Ўзбекча Кирилл алифбосида):")}
                  </label>
                  <input
                    type="text"
                    value={dishNameCyrillic}
                    onChange={(e) => setDishNameCyrillic(e.target.value)}
                    placeholder={ui("masalan: Қозон Кабоб (bo'sh qolsa avtomatik o'giriladi)")}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />
                </div>

                {[
                  ['name_ru', 'Ruscha nomi (ixtiyoriy):'], ['name_en', 'Inglizcha nomi (ixtiyoriy):'],
                  ['description_ru', 'Ruscha tavsif'], ['description_en', 'Inglizcha tavsif'],
                ].map(([key, caption]) => <label key={key} className="block text-xs font-semibold text-theme-muted">
                  {ui(caption)}
                  <input value={dishTranslations[key] || ''} onChange={event => setDishTranslations(previous => ({...previous, [key]: event.target.value}))} className="mt-1 w-full rounded-xl border border-theme-border bg-black/30 px-3 py-2 text-white" />
                </label>)}

                <div className="sm:col-span-2 p-3 rounded-2xl bg-amber-500/10 border border-amber-500/30">
                  <label htmlFor="menu-dish-station" className="block text-xs font-bold text-amber-300 mb-1">
                    {ui("🖨️ Oshxona stansiyasi *")}
                  </label>
                  <select id="menu-dish-station"
                    value={dishKitchenStation}
                    onChange={(e) => setDishKitchenStation(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-amber-500/40 text-xs text-white focus:outline-none focus:border-amber-400 font-bold"
                    required
                  >
                    <option value="hot_kitchen">{printerSettings?.kitchen1_title || '1-Oshxona'}</option>
                    <option value="cold_kitchen">{printerSettings?.kitchen2_title || '2-Oshxona'}</option>
                    <option value="bar">{printerSettings?.bar_title || ui('Bar')}</option>
                    <option value="customer_only">{ui("Kassa")}</option>
                    <option value="all_kitchens">{ui("📢 Har ikkala oshxona")}</option>
                  </select>
                  <span className="text-[10px] text-theme-muted mt-1 block">
                    {printerSettings ? ui("Printer: {0}", stationPrinter || 'Belgilanmagan') : ui('Printer manzili yuklanmadi yoki tekshirilmoqda.')}
                  </span>
                </div>

                {/* Tortiladigan taom: baliq, go'sht, tovuq */}
                <div className="sm:col-span-2 p-3 rounded-2xl bg-cyan-500/10 border border-cyan-500/30">
                  <label className="flex items-start gap-2.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={dishIsWeighted}
                      onChange={(e) => setDishIsWeighted(e.target.checked)}
                      className="mt-0.5 w-4 h-4 accent-cyan-500 shrink-0"
                    />
                    <span>
                      <span className="block text-xs font-bold text-cyan-300">
                        {ui("⚖️ Tortiladigan taom (baliq, go'sht, tovuq)")}
                      </span>
                      <span className="block text-[10px] text-theme-muted mt-0.5">
                        {ui("Narx tanlangan birlik uchun. Buyurtmani oshxonaga darhol yuborish mumkin. Mijoz hisobini chiqarish uchun miqdor yoki yakuniy narxni kiriting.")}
                      </span>
                    </span>
                  </label>

                  {dishIsWeighted && (
                    <div className="mt-2.5 pl-6.5">
                      <label className="block text-[10px] font-bold text-cyan-300 mb-1">
                        {ui("O'lchov birligi:")}
                      </label>
                      <select
                        value={dishUnit}
                        onChange={(e) => setDishUnit(e.target.value)}
                        className="w-full sm:w-48 px-3 py-2 rounded-xl bg-slate-900 border border-cyan-500/40 text-xs text-white font-bold focus:outline-none focus:border-cyan-400"
                      >
                        <option value="kg">{ui("kg — kilogramm (baliq, go'sht)")}</option>
                        <option value="l">{ui("l — litr (quyma ichimlik)")}</option>
                        <option value="g">{ui("g — gramm")}</option>
                      </select>
                    </div>
                  )}
                </div>

                <div>
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {dishIsWeighted ? ui("Narxi — 1 {0} uchun (so'm): *", dishUnit) : ui("Narxi (so'm): *")}
                  </label>
                  <input
                    type="number"
                    value={dishPrice}
                    onChange={(e) => setDishPrice(e.target.value)}
                    placeholder={dishIsWeighted ? ui("1 {0} narxi, masalan: 120000", dishUnit) : ui('masalan: 45000')}
                    className={`w-full px-3.5 py-2.5 rounded-xl bg-black/30 border text-xs text-white placeholder-zinc-500 focus:outline-none ${
                      dishIsWeighted
                        ? 'border-cyan-500/40 focus:border-cyan-400'
                        : 'border-theme-border focus:border-theme-primary'
                    }`}
                    required
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Kategoriya: *")}
                  </label>
                  <select
                    value={dishCategory}
                    onChange={(e) => setDishCategory(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white focus:outline-none focus:border-theme-primary"
                    required
                  >
                    <option value="">{ui("Tanlang")}</option>
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.icon} {getCategoryName(c)}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Tayyorlanish vaqti (daqiqa):")}
                  </label>
                  <input
                    type="number"
                    value={dishPrepTime}
                    onChange={(e) => setDishPrepTime(e.target.value)}
                    placeholder="15"
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Kaloriyasi (kcal):")}
                  </label>
                  <input
                    type="number"
                    value={dishCalories}
                    onChange={(e) => setDishCalories(e.target.value)}
                    placeholder="450"
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-theme-muted mb-1">
                    {ui("Taom Haqida / Tarkibi:")}
                  </label>
                  <textarea
                    value={dishDescription}
                    onChange={(e) => setDishDescription(e.target.value)}
                    placeholder={ui("Taom tarkibi va lazzati haqida qisqacha ma'lumot...")}
                    rows={2}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />
                </div>

                {/* Image Section */}
                <div className="sm:col-span-2 space-y-2">
                  <label className="block text-xs font-semibold text-theme-muted">
                    {ui("Taom Rasmi (URL yoki Fayl yuklash):")}
                  </label>
                  
                  <input
                    type="text"
                    value={dishImageUrl}
                    onChange={(e) => setDishImageUrl(e.target.value)}
                    placeholder={ui("Rasm havolasi (masalan: https://images.unsplash.com/...)")}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/30 border border-theme-border text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-theme-primary"
                  />

                  <div className="flex items-center gap-3">
                    <label className="flex-1 cursor-pointer flex items-center justify-center gap-2 p-2.5 rounded-xl border border-dashed border-theme-border hover:border-theme-primary bg-black/20 text-xs text-theme-muted hover:text-white transition-all">
                      <Upload className="w-4 h-4 text-theme-primary" />
                      <span>{dishImageFile ? dishImageFile.name : ui("Kompyuterdan rasm yuklash")}</span>
                      <input
                        type="file"
                        accept="image/*"
                        onChange={(e) => setDishImageFile(e.target.files[0] || null)}
                        className="hidden"
                      />
                    </label>

                    {(dishImageUrl || dishImageFile) && (
                      <div className="w-12 h-12 rounded-xl bg-black/40 border border-theme-border overflow-hidden shrink-0">
                        <img
                          src={dishImageFile ? URL.createObjectURL(dishImageFile) : dishImageUrl}
                          alt={ui("Preview")}
                          className="w-full h-full object-cover"
                        />
                      </div>
                    )}
                  </div>
                </div>

                {/* Toggles */}
                <div className="sm:col-span-2 flex flex-wrap items-center gap-4 pt-1">
                  <label className="flex items-center gap-2 cursor-pointer text-xs text-white">
                    <input
                      type="checkbox"
                      checked={dishIsAvailable}
                      onChange={(e) => setDishIsAvailable(e.target.checked)}
                      className="rounded accent-theme-primary w-4 h-4"
                    />
                    <span>{ui("Taom sotuvda mavjud (is_available)")}</span>
                  </label>

                  <label className="flex items-center gap-2 cursor-pointer text-xs text-white">
                    <input
                      type="checkbox"
                      checked={dishIsFeatured}
                      onChange={(e) => setDishIsFeatured(e.target.checked)}
                      className="rounded accent-theme-primary w-4 h-4"
                    />
                    <span>{ui("🔥 Tavsiya etiladi (is_featured)")}</span>
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer text-xs text-white">
                    <input type="checkbox" checked={dishShowOnCustomerMenu}
                      onChange={event => setDishShowOnCustomerMenu(event.target.checked)}
                      className="rounded accent-theme-primary w-4 h-4" />
                    <span>{ui("Mijoz menyusida ko‘rsatilsin")}</span>
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer text-xs text-white">
                    <input type="checkbox" checked={dishShowInRecommendations}
                      onChange={event => setDishShowInRecommendations(event.target.checked)}
                      className="rounded accent-theme-primary w-4 h-4" />
                    <span>{ui('Mijoz menyusidagi “Tavsiya etamiz”ga qo‘shilsin')}</span>
                  </label>
                  <p className="w-full text-xs text-theme-muted">{ui('Belgilangan taom bosh sahifa va QR menyuda faqat “Tavsiya etamiz”da chiqadi. Yashirish va stop-list sozlamalari ham amal qiladi.')}</p>
                </div>
              </div>

              <div className="shrink-0 pt-2 flex items-center justify-end gap-2 border-t border-theme-border/60">
                <button
                  type="button"
                  onClick={() => setShowDishModal(false)}
                  className="px-4 py-2.5 rounded-xl bg-white/5 hover:bg-white/10 text-theme-muted hover:text-white text-xs font-semibold"
                >
                  {ui("Bekor qilish")}
                </button>
                <button
                  type="submit"
                  disabled={savingDish}
                  className="px-5 py-2.5 rounded-xl bg-theme-primary hover:bg-theme-primary-hover text-white text-xs font-bold shadow-glow disabled:opacity-50"
                >
                  {savingDish ? ui('Saqlanmoqda...') : (editingDish ? ui('Saqlash') : ui('Qo\'shish'))}
                </button>
              </div>
            </form>
          </div>
        </div>
      , document.body)}

      <ThermalReceiptModal
        isOpen={thermalOpen}
        onClose={() => setThermalOpen(false)}
        title={thermalTitle}
        rawText={thermalRawText}
        printDocument={thermalPrintDocument}
        restaurantId={restaurantId}
        paperWidth={80}
      />

      {/* Kassa oynasi — to'lov turi, naqd qaytimi, nasiya */}
      <CheckoutModal
        isOpen={!!checkoutOrder}
        onClose={() => setCheckoutOrder(null)}
        order={checkoutOrder}
        tableLabel={checkoutTableLabel}
        onPaid={(res) => {
          setCheckoutOrder(null);
          if (res?.raw_text) {
            setThermalRawText(res.raw_text);
            setThermalPrintDocument(res.print_document || null);
            setThermalTitle(ui("Hisob Cheki — {0}", checkoutTableLabel));
            setThermalOpen(true);
          }
          loadAll();
        }}
      />

      {/* Table Bill & Checkout Modal */}
      <BillModal
        isOpen={billModalOpen}
        onClose={() => setBillModalOpen(false)}
        tableId={selectedBillTable?.id}
        tableNumber={selectedBillTable?.number}
        isStaff={true}
        onTableCleared={loadAll}
      />

      {/* Booking / Reservation Modal */}
      <BookingModal
        appearance={tab === 'tables' ? 'tables' : 'default'}
        isOpen={bookingModalOpen}
        onClose={() => setBookingModalOpen(false)}
        table={selectedBookingTable}
        tables={tables}
        onBookingConfirmed={() => {
          setBookingModalOpen(false);
          loadAll();
        }}
      />
      <StaffDismissDialog staff={staffToDismiss} permanent={staffPurge} busy={staffActionLoading !== null} error={staffDismissError} onClose={() => { if (staffActionLoading === null) setStaffToDismiss(null); }} onConfirm={confirmDismissStaff} />
      {staffCredentials && <StaffCredentialsDialog canReveal={user?.role === 'admin'} key={staffCredentials.id} person={staffCredentials} onClose={() => setStaffCredentials(null)} onSaved={updated => {
        setStaff(previous => previous.map(person => person.id === updated.id ? updated : person));
        setStaffCredentials(null);
        setStaffNotice({ type: 'success', message: 'Kirish ma’lumotlari yangilandi.' });
      }} />}
    </div></div></ReportPeriodProvider>
  );
};

export default AdminDashboard;

