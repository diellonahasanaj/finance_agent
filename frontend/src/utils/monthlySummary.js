export function toMonthlySummaryView(summary) {
  const categoryBreakdown = summary?.categoryBreakdown;
  const categories =
    categoryBreakdown && typeof categoryBreakdown === "object" && !Array.isArray(categoryBreakdown)
      ? categoryBreakdown
      : {};

  return {
    totalIncome: finiteNumberOrNull(summary?.totalIncome),
    totalExpenses: finiteNumberOrNull(summary?.totalExpenses),
    savingsRate: finiteNumberOrNull(summary?.savingsRate),
    budgetAlertCount: Array.isArray(summary?.budgetViolations)
      ? summary.budgetViolations.length
      : null,
    hasActivity:
      Object.keys(categories).length > 0 ||
      (finiteNumberOrNull(summary?.totalIncome) ?? 0) !== 0 ||
      (finiteNumberOrNull(summary?.totalExpenses) ?? 0) !== 0,
  };
}

export function monthlySummaryErrorMessage(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (typeof error?.message === "string" && error.message.trim()) return error.message;
  return "Unable to load this month's financial summary.";
}

function finiteNumberOrNull(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}
