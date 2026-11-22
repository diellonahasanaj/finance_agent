export function transactionTypeFromRoute(state) {
  return state?.type === "income" ? "income" : "expense";
}

export function isValidTransactionDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export function isValidTransactionAmount(value) {
  const amount = Number(value);
  return Number.isFinite(amount) && amount > 0;
}

export function createTransactionRequest(type, formData) {
  const amount = Number(formData.amount);
  return {
    endpoint: type === "income" ? "/finance/income" : "/finance/expense",
    payload: {
      amount,
      date: formData.date,
      ...(type === "income"
        ? { source: formData.source || "Salary" }
        : { category: formData.category || "General", description: formData.description }),
    },
  };
}
