export interface ImportResult {
  success: boolean;
  imported_count?: number;
  duplicate_count?: number;
  errors?: Array<{ record?: number; message?: string }>;
  message?: string;
}

export function importSuccessSummary(entity: string, result: ImportResult): string;
export function importErrorMessage(error: unknown, fallback?: string): string;
