import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

// posLabels.js imports JSON the way the build tool allows; Node needs the attribute, so it is loaded from a copy.
const utils = new URL('../src/utils/', import.meta.url);
const copy = join(mkdtempSync(join(tmpdir(), 'labels-')), 'labels.mjs');
writeFileSync(copy, readFileSync(new URL('posLabels.js', utils), 'utf8')
  .replace("from './latinToCyrillic.js'", `from '${new URL('latinToCyrillic.js', utils)}'`)
  .replace("from './interfaceLabels.json';", `from '${new URL('interfaceLabels.json', utils)}' with { type: 'json' };`));
const { formatUiLabel } = await import(pathToFileURL(copy));
const server = name => readFileSync(new URL(`../../backend/app/${name}`, import.meta.url), 'utf8');

test('messages of the new till and report actions are shown in Russian and English', () => {
  const files = ['services/order_adjustments.py', 'services/order_split.py', 'services/report_shifts.py', 'services/report_analysis.py', 'routers/dish_comments.py'];
  let checked = 0;
  for (const file of files) {
    for (const match of server(file).matchAll(/HTTPException\(\d{3},\s*(?:'([^'\n]+)'|"([^"\n]+)")\)/g)) {
      const text = match[1] ?? match[2];
      checked += 1;
      assert.notEqual(formatUiLabel(text, 'ru'), text, `ru ${file}: ${text}`);
      assert.notEqual(formatUiLabel(text, 'en'), text, `en ${file}: ${text}`);
    }
  }
  assert.ok(checked > 15, String(checked));
});

test('numbers and guest names in a server message are carried into the translation', () => {
  assert.equal(formatUiLabel('Kassir uchun ruxsat etilgan maksimal chegirma 10% (kiritilgan: 15.5%)', 'ru'), 'Максимальная скидка кассира — 10% (введено: 15.5%)');
  assert.equal(formatUiLabel("«Mehmon 3» da taom bor. Avval taomni boshqa mehmonga o'tkazing", 'en'), '«Guest 3» has dishes. Move them to another guest first');
  const abc = 'ABC: tushumning birinchi 70% i A, keyingi 20% i B, qolgan 10% i C. XYZ: haftalik miqdor o‘zgaruvchanligi 10% gacha X, 25% gacha Y, undan ko‘p Z.';
  assert.match(formatUiLabel(abc, 'ru'), /^ABC: первые 70% выручки — A, следующие 20% — B, остальные 10% — C\. XYZ: .*по неделям до 10% — X, до 25% — Y/);
  assert.equal(formatUiLabel(abc, 'uz'), abc);
  assert.match(formatUiLabel('Yopilish vaqti yo‘q 4 ta eski savdo davrga kiritilmadi (butun restoran bo‘yicha).', 'ru'), /: 4;/);
  assert.equal(formatUiLabel('Bunday xabar yo‘q', 'ru'), 'Bunday xabar yo‘q');
});

test('the patterns match the sentences the server really builds', () => {
  const final = server('services/report_final.py');
  assert.match(final, /f'ABC: tushumning birinchi \{a:g\}% i A, keyingi \{b:g\}% i B, qolgan \{c:g\}% i C\. '/);
  assert.match(final, /f'XYZ: \{unit\} miqdor o‘zgaruvchanligi \{x:g\}% gacha X, \{y:g\}% gacha Y, undan ko‘p Z\.'/);
  assert.match(server('services/order_items.py'), /f"«Mehmon \{used\}» da taom bor\. Avval taomni boshqa mehmonga o'tkazing"/);
  assert.match(server('services/order_adjustments.py'), /Kassir uchun ruxsat etilgan maksimal chegirma /);
});

test('server notes written in Uzbek carry no Russian words and are translated', () => {
  for (const text of ['Kassaga kirim va xarajatlar smena bo‘yicha kiritiladi; buyurtma turiga ajratilmaydi.',
    'Kassaga kirim va xarajatlar smena yopilganda kiritiladi; ochiq smenada ular hali yo‘q.',
    '«Ochiq buyurtmalar» — hozir ochiq turgan hisoblar (o‘tgan davr uchun tarixi saqlanmaydi).']) {
    assert.ok(server('services/report_final.py').includes(`'${text}'`), text);
    assert.doesNotMatch(text, /[а-яё]/i);
    assert.notEqual(formatUiLabel(text, 'ru'), text, text);
  }
});

test('the refusal to close a shift with unpaid bills is shown in Russian and English', () => {
  const written = server('services/shift_reports.py').match(/"message": f"(Smena yopilmadi:[^"]+)"/)[1];
  const message = written.replace('{open_orders_count}', '9');
  assert.match(formatUiLabel(message, 'ru'), /^Смена не закрыта: неоплаченных заказов — 9\. /);
  assert.match(formatUiLabel(message, 'en'), /^The shift was not closed\. Unpaid orders: 9\. /);
});
