export type TransactionType = "income" | "expense";

export function transactionTypeFromRoute(state: unknown): TransactionType;
export function isValidTransactionDate(value: unknown): boolean;
export function isValidTransactionAmount(value: unknown): boolean;
export function createTransactionRequest(
  type: TransactionType,
  formData: { amount: string | number; date: string; source?: string; category?: string; description?: string }
): { endpoint: string; payload: Record<string, string | number | undefined> };
