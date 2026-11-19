// Lotin alifbosidan Kirill alifbosiga avtomatik o'girish (O'zbekcha)
export const latinToCyrillic = (text) => {
  if (!text || typeof text !== 'string') return text || '';

  let res = text.replace(/([oOgG])[‘’ʻʼ`]/g, "$1'");

  // Murakkab harflar (2 ta harfli)
  const map2 = [
    { l: "o'", c: 'ў' },
    { l: "O'", c: 'Ў' },
    { l: "g'", c: 'ғ' },
    { l: "G'", c: 'Ғ' },
    { l: 'sh', c: 'ш' },
    { l: 'Sh', c: 'Ш' },
    { l: 'SH', c: 'Ш' },
    { l: 'ch', c: 'ч' },
    { l: 'Ch', c: 'Ч' },
    { l: 'CH', c: 'Ч' },
    { l: 'yo', c: 'ё' },
    { l: 'Yo', c: 'Ё' },
    { l: 'YO', c: 'Ё' },
    { l: 'yu', c: 'ю' },
    { l: 'Yu', c: 'Ю' },
    { l: 'YU', c: 'Ю' },
    { l: 'ya', c: 'я' },
    { l: 'Ya', c: 'Я' },
    { l: 'YA', c: 'Я' },
    { l: 'ye', c: 'е' },
    { l: 'Ye', c: 'Е' },
    { l: 'YE', c: 'Е' },
  ];

  map2.forEach(({ l, c }) => {
    res = res.replaceAll(l, c);
  });

  // Yagona harflar
  const map1 = {
    a: 'а', A: 'А',
    b: 'б', B: 'Б',
    d: 'д', D: 'Д',
    e: 'е', E: 'Е',
    f: 'ф', F: 'Ф',
    g: 'г', G: 'Г',
    h: 'ҳ', H: 'Ҳ',
    i: 'и', I: 'И',
    j: 'ж', J: 'Ж',
    k: 'к', K: 'К',
    l: 'л', L: 'Л',
    m: 'м', M: 'М',
    n: 'н', N: 'Н',
    o: 'о', O: 'О',
    p: 'п', P: 'П',
    q: 'қ', Q: 'Қ',
    r: 'р', R: 'Р',
    s: 'с', S: 'С',
    t: 'т', T: 'Т',
    u: 'у', U: 'У',
    v: 'в', V: 'В',
    x: 'х', X: 'Х',
    y: 'й', Y: 'Й',
    z: 'з', Z: 'З',
  };

  res = res.replace(/(^|[^\p{L}])([eE])/gu, (_, prefix, letter) => prefix + (letter === 'E' ? 'Э' : 'э'));
  return res.split('').map((char) => map1[char] || char).join('');
};
