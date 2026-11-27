export function stripResetTokenFromUrl(
  href: string,
  history: Pick<History, "state" | "replaceState">
): string | null;

export function stripTokenFromUrl(
  href: string,
  history: Pick<History, "state" | "replaceState">,
  parameter?: string
): string | null;
