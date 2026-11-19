// Fallbacks for dishes already present in older menus without translated names.
// A restaurant's own translation always takes precedence.
const names = [
  ['Taomlar', 'Блюда', 'Dishes'], ['Ichimliklar', 'Напитки', 'Drinks'],
  ['Asosiy taomlar', 'Основные блюда', 'Main dishes'], ['Salatlar','Салаты','Salads'],
  ['Non','Хлеб','Bread'], ['Choy','Чай','Tea'], ['Напиткa','Напитки','Drinks'],
  ['Banichniy ichimliklar','Напитки в банках','Canned drinks'], ['Sovus','Соус','Sauce'],
  ['Salat','Салат','Salad'], ['Piva','Пиво','Beer'], ['Aroq / Vino','Водка / Вино','Vodka / Wine'],
  ['Sigaret','Сигареты','Cigarettes'], ['Semichka','Семечки','Sunflower seeds'],
  ['Palov','Плов','Pilaf'], ['Choy (Piola)','Чай (пиала)','Tea (cup)'], ['Somsa','Самса','Samsa'],
  ['Buxanka','Буханка','Bread loaf'], ['Chorak','Четверть','Quarter loaf'], ['Asartiy Non','Хлебное ассорти','Bread assortment'],
  ['Patir','Патыр','Patir flatbread'], ['Qizil Patir','Красный патыр','Red patir flatbread'],
  ['Bez gaz','Вода без газа','Still water'], ['Gaz suv','Газированная вода','Sparkling water'],
  ['Sharbat','Сок','Juice'], ['Limon sharbat','Лимонный сок','Lemon juice'],
  ['Sovus kabob','Кебаб в соусе','Kebab in sauce'], ['Shashlik Ijjan','Шашлык ижжан','Ijjan shashlik'],
  ['Kshoniy shashlik','Кшоний шашлык','Kshoniy shashlik'], ['Shor Kabob','Шор-кебаб','Shor kebab'],
  ['Baliq','Рыба','Fish'], ['Falga baliq','Рыба в фольге','Fish in foil'], ['Sovusa Baliq','Рыба в соусе','Fish in sauce'],
  ['Stek','Стейк','Steak'], ['Qoy shashlik','Шашлык из баранины','Lamb shashlik'], ['Dumba','Курдюк','Fat tail'],
  ['Kok choy','Зелёный чай','Green tea'], ['Qora choy','Чёрный чай','Black tea'], ['Limon chay qora','Чёрный чай с лимоном','Black tea with lemon'],
  ['Kok lemon choy','Зелёный чай с лимоном','Green tea with lemon'], ['Kofe','Кофе','Coffee'], ['Tort','Торт','Cake'],
  ['Moxito','Мохито','Mojito'], ['Toshkent suv','Ташкентская вода','Tashkent water'], ['Kovun','Дыня','Melon'],
  ['Chakki','Чакка','Chakka'], ['Morojnin','Мороженое','Ice cream'], ['Muz','Лёд','Ice'], ['Xaruz','Арбуз','Watermelon'],
  ['Ajji burch','Острый перец','Hot pepper'], ['Meva','Фрукты','Fruit'], ['Achiq chuchuk','Ачичук','Achichuk salad'],
  ['Achchiq chuchuk','Ачичук','Achichuk salad'], ['Svijiy salat','Свежий салат','Fresh salad'], ['Svejiy salat','Свежий салат','Fresh salad'],
  ['Obishniy salat','Обычный салат','Classic salad'], ['Sezir','Цезарь','Caesar salad'], ['3 kunlik','Трёхдневный','Three-day'],
  ['Bez filtir','Нефильтрованное','Unfiltered'], ['Piva set','Пивной набор','Beer set'], ['Araq 100 gr','Водка 100 г','Vodka 100 g'],
  ['Sigraet 1 ta','Сигарета (1 шт.)','Single cigarette'], ['Жажигалка','Зажигалка','Lighter'], ['Chips','Чипсы','Chips'],
  ['Suxarik','Сухарики','Croutons'], ['Qurt','Курт','Qurt'],
];

const byName = new Map(names.map(([name, ru, en]) => [name.toLowerCase(), {ru, en}]));
export const menuNameFallback = (name, lang) => byName.get(name?.trim().toLowerCase())?.[lang] || name || '';
