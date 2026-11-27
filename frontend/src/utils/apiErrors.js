export function getApiErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => item?.msg)
      .filter((message) => typeof message === "string" && message.trim());
    if (messages.length) return messages.join("; ");
  }
  if (typeof detail?.message === "string" && detail.message.trim()) return detail.message;
  return fallback;
}
