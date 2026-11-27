export function recordsForMonth<T extends { date?: string | null }>(records: T[], month: string): T[];
export function budgetsForMonth<T extends { month?: string | null }>(budgets: T[], month: string): T[];
