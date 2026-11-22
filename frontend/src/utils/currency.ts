const supportedCurrencies = new Set(["USD", "EUR", "GBP", "CHF", "PLN"]);

export function getPreferredCurrency(): string {
  if (typeof window === "undefined") return "USD";
  const stored = window.localStorage.getItem("currency")?.toUpperCase();
  return stored && supportedCurrencies.has(stored) ? stored : "USD";
}

export function formatCurrency(
  amount: number | null | undefined,
  currency = getPreferredCurrency(),
): string {
  if (amount == null || !Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(amount);
}

export function formatCurrencyText(text: string): string {
  return text.replace(/\$\s*(-?\d[\d,]*(?:\.\d+)?)/g, (_match, amount: string) =>
    formatCurrency(Number(amount.replace(/,/g, ""))),
  );
}

export function getLocalMonth(date = new Date()): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}
