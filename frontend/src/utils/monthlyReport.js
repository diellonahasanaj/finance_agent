export function recordsForMonth(records, month) {
  return records.filter((record) => typeof record?.date === "string" && record.date.slice(0, 7) === month);
}

export function budgetsForMonth(budgets, month) {
  return budgets.filter((budget) => budget?.month === month);
}
