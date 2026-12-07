import React, { createContext, useContext, useState, useEffect } from 'react';

import { latinToCyrillic } from '../utils/latinToCyrillic';
import { formatUiLabel } from '../utils/posLabels';
import { menuNameFallback } from '../utils/menuNames';
import { isLanguage, languagePreferenceKey, readLanguagePreference } from '../utils/languagePreference';
export { latinToCyrillic };

// 4 xil til lug'ati: uz (Lotin), oz (Kirill - Салом), ru (Русский), en (English)
const translations = {
  uz: {
    welcome: 'Xush kelibsiz!',
    hello: 'Salom',
    menu: 'Menyu',
    order: 'Buyurtma',
    cart: 'Savat',
    table: 'Stol',
    waiter: 'Ofitsiant',
    callWaiter: 'Ofitsiantni chaqirish',
    bill: 'Hisob cheki',
    total: 'Jami',
    subtotal: 'Oraliq hisob',
    serviceFee: 'Xizmat haqi',
    discount: 'Chegirma',
    pay: "To'lov",
    cash: 'Naqd',
    card: 'Karta',
    click: 'Click / Payme',
    debt: 'Nasiya (Qarz)',
    ready: 'Tayyor',
    preparing: 'Tayyorlanmoqda',
    delivered: 'Yetkazib berildi',
    pending: 'Kutilmoqda',
    searchFood: 'Taomlarni qidirish...',
    addToCart: "Savatga qo'shish",
    viewCart: "Savatni ko'rish",
    emptyCart: "Savatchangiz bo'sh",
    sendToKitchen: 'Oshxonaga yuborish',
    checkout: "To'lov / Hisob",
    settings: 'Sozlamalar',
    language: 'Til',
    kitchen1: '1-Oshxona (Qozon taomlari)',
    kitchen2: '2-Oshxona (Baliq / Somsa)',
    bar: 'Bar / Ichimliklar',
    printerCustomer: '1-Printer (Mijoz kassa cheki)',
    printerKitchen1: '2-Printer (1-Oshxona: Qozon)',
    printerKitchen2: '3-Printer (2-Oshxona: Baliq/Somsa)',
    testPrint: 'Test chop etish',
    save: 'Saqlash',
    close: 'Yopish',
    reviews: 'Fikr va izohlar',
  },
  oz: {
    welcome: 'Хуш келибсиз!',
    hello: 'Салом',
    menu: 'Меню',
    order: 'Буюртма',
    cart: 'Сават',
    table: 'Стол',
    waiter: 'Официант',
    callWaiter: 'Официантни чақириш',
    bill: 'Ҳисоб чеки',
    total: 'Жами',
    subtotal: 'Оралиқ ҳисоб',
    serviceFee: 'Хизмат ҳақи',
    discount: 'Чегирма',
    pay: 'Тўлов',
    cash: 'Нақд',
    card: 'Карта',
    click: 'Click / Payme',
    debt: 'Насия (Қарз)',
    ready: 'Тайёр',
    preparing: 'Тайёрланмоқда',
    delivered: 'Етказиб берилди',
    pending: 'Кутилмоқда',
    searchFood: 'Таомларни қидириш...',
    addToCart: 'Саватга қўшиш',
    viewCart: 'Саватни кўриш',
    emptyCart: 'Саватчангиз бўш',
    sendToKitchen: 'Ошхонага юбориш',
    checkout: 'Тўлов / Ҳисоб',
    settings: 'Созламалар',
    language: 'Тил',
    kitchen1: '1-Ошхона (Қозон таомлари)',
    kitchen2: '2-Ошхона (Балиқ / Сомса)',
    bar: 'Бар / Ичимликлар',
    printerCustomer: '1-Принтер (Мижоз касса чеки)',
    printerKitchen1: '2-Принтер (1-Ошхона: Қозон)',
    printerKitchen2: '3-Принтер (2-Ошхона: Балиқ/Сомса)',
    testPrint: 'Тест чоп этиш',
    save: 'Сақлаш',
    close: 'Ёпиш',
    reviews: 'Фикр ва изоҳлар',
  },
  ru: {
    welcome: 'Добро пожаловать!',
    hello: 'Здравствуйте',
    menu: 'Меню',
    order: 'Заказ',
    cart: 'Корзина',
    table: 'Стол',
    waiter: 'Официант',
    callWaiter: 'Вызвать официанта',
    bill: 'Счет / Чек',
    total: 'Итого',
    subtotal: 'Сумма',
    serviceFee: 'Обслуживание',
    discount: 'Скидка',
    pay: 'Оплата',
    cash: 'Наличные',
    card: 'Карта',
    click: 'Click / Payme',
    debt: 'В долг',
    ready: 'Готово',
    preparing: 'Готовится',
    delivered: 'Доставлено',
    pending: 'В ожидании',
    searchFood: 'Поиск блюд...',
    addToCart: 'В корзину',
    viewCart: 'Посмотреть корзину',
    emptyCart: 'Корзина пуста',
    sendToKitchen: 'На кухню',
    checkout: 'К оплате',
    settings: 'Настройки',
    language: 'Язык',
    kitchen1: '1-Кухня (Казанные блюда)',
    kitchen2: '2-Кухня (Рыба / Самса)',
    bar: 'Бар / Напитки',
    printerCustomer: '1-Принтер (Чек для клиента)',
    printerKitchen1: '2-Принтер (1-Кухня: Казан)',
    printerKitchen2: '3-Принтер (2-Кухня: Рыба/Самса)',
    testPrint: 'Тестовая печать',
    save: 'Сохранить',
    close: 'Закрыть',
    reviews: 'Отзывы',
  },
  en: {
    welcome: 'Welcome!',
    hello: 'Hello',
    menu: 'Menu',
    order: 'Order',
    cart: 'Cart',
    table: 'Table',
    waiter: 'Waiter',
    callWaiter: 'Call Waiter',
    bill: 'Bill / Receipt',
    total: 'Total',
    subtotal: 'Subtotal',
    serviceFee: 'Service Fee',
    discount: 'Discount',
    pay: 'Payment',
    cash: 'Cash',
    card: 'Card',
    click: 'Click / Payme',
    debt: 'Debt / Tab',
    ready: 'Ready',
    preparing: 'Preparing',
    delivered: 'Delivered',
    pending: 'Pending',
    searchFood: 'Search dishes...',
    addToCart: 'Add to Cart',
    viewCart: 'View Cart',
    emptyCart: 'Your cart is empty',
    sendToKitchen: 'Send to Kitchen',
    checkout: 'Checkout',
    settings: 'Settings',
    language: 'Language',
    kitchen1: '1-Kitchen (Cauldron / Hot)',
    kitchen2: '2-Kitchen (Fish / Samsa)',
    bar: 'Bar / Drinks',
    printerCustomer: 'Printer 1 (Customer Bill)',
    printerKitchen1: 'Printer 2 (Kitchen 1: Cauldron)',
    printerKitchen2: 'Printer 3 (Kitchen 2: Fish/Samsa)',
    testPrint: 'Test Print',
    save: 'Save',
    close: 'Close',
    reviews: 'Reviews',
  },
};

const LanguageContext = createContext({ lang: 'uz', ui: (text, ...values) => formatUiLabel(text, 'uz', ...values) });

export const LanguageProvider = ({ children, user = null }) => {
  const key = languagePreferenceKey(user);
  const [choices, setChoices] = useState({});
  // Derive from the current account on the first render after login, so the
  // dashboard never flashes the public menu's language or another staff member's.
  const lang = choices[key] || readLanguagePreference(localStorage, user);

  useEffect(() => {
    document.documentElement.lang = { uz: 'uz-Latn', oz: 'uz-Cyrl', ru: 'ru', en: 'en' }[lang];
  }, [lang]);
  const ui = React.useCallback((text, ...values) => formatUiLabel(text, lang, ...values), [lang]);

  const setLang = (newLang) => {
    if (isLanguage(newLang)) {
      setChoices(previous => ({ ...previous, [key]: newLang }));
      try { localStorage.setItem(key, newLang); } catch { /* Keep the current session usable without browser storage. */ }
    }
  };

  const t = (key) => {
    return translations[lang]?.[key] || translations['uz']?.[key] || key;
  };

  // Taom yoki kategoriya nomini joriy tilda chiqarish yordamchisi
  const getLocalizedName = React.useCallback((item) => {
    if (!item) return '';
    if (lang === 'ru' && item.name_ru) return item.name_ru;
    if (lang === 'en' && item.name_en) return item.name_en;
    if (lang === 'oz') {
      if (item.name_cyrillic) return item.name_cyrillic;
      return latinToCyrillic(item.name || '');
    }
    return menuNameFallback(item.name, lang);
  }, [lang]);

  const getDishName = React.useCallback((value) => {
    const item = typeof value === 'string' ? { name: value } : value;
    if (!item) return '';
    if (lang === 'ru' && key !== 'restaron_language') {
      return latinToCyrillic(item.name || item.menu_item_name || item.dish_name || '');
    }
    return getLocalizedName(item);
  }, [lang, key, getLocalizedName]);

  const getLocalizedDesc = React.useCallback((item) => {
    if (!item) return '';
    if (lang === 'ru' && item.description_ru) return item.description_ru;
    if (lang === 'en' && item.description_en) return item.description_en;
    if (lang === 'oz') {
      if (item.description_cyrillic) return item.description_cyrillic;
      return latinToCyrillic(item.description || '');
    }
    return item.description || '';
  }, [lang]);

  return (
    <LanguageContext.Provider
      value={{
        lang,
        setLang,
        ui,
        t,
        getLocalizedName,
        getDishName,
        getCategoryName: getDishName,
        getLocationName: getDishName,
        getLocalizedDesc,
        availableLanguages: [
          { code: 'uz', label: "O'zbekcha", flag: '🇺🇿' },
          { code: 'oz', label: 'Ўзбекча', flag: '🇺🇿' },
          { code: 'ru', label: 'Русский', flag: '🇷🇺' },
          { code: 'en', label: 'English', flag: '🇬🇧' },
        ],
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
};

export const useLanguage = () => useContext(LanguageContext);

export const useUiLabel = () => useLanguage().ui;
