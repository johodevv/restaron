// Messages the owner removed from the screen; the server's report stays unchanged.
export function visibleReportWarnings(warnings = []) {
  const hiddenWarnings = new Set([
    'Kategoriya savdosi taom satrlari summasidan; umumiy chegirma va xizmat alohida hisoblanadi.',
    'Taom savdosi satr narxidan; umumiy chegirma va xizmat ulushi taomga taxminiy taqsimlanmagan.',
    'Ayrim eski bekor qilishlarda summa qayd etilmagan; bekor summasi to‘liq emas.',
  ]);
  return warnings.filter(text => !hiddenWarnings.has(text));
}
