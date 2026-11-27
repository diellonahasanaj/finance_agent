export function importSuccessSummary(entity, result) {
  if (!result || result.success !== true) {
    throw new Error(importErrorMessage(result));
  }
  const imported = Number.isInteger(result.imported_count) ? result.imported_count : 0;
  const duplicates = Number.isInteger(result.duplicate_count) ? result.duplicate_count : 0;
  return `${entity.toUpperCase()}: imported ${imported} record(s); skipped ${duplicates} duplicate(s).`;
}

export function importErrorMessage(error, fallback = "Failed to import data") {
  const body = error?.response?.data ?? error;
  let message = body?.message;
  if (!message && body?.error) {
    message = typeof body.error.message === "string"
      ? body.error.message
      : body.error.message?.message;
  }
  if (!message && typeof body?.detail === "string") message = body.detail;

  const details = Array.isArray(body?.errors)
    ? body.errors
    : Array.isArray(body?.error?.message?.errors)
      ? body.error.message.errors
      : [];
  const detailLines = details.map((item) => {
    const location = item.record ? `Record ${item.record}` : "Record";
    return `${location}: ${item.message || "Invalid data"}`;
  });
  return [message || fallback, ...detailLines].join("\n");
}
