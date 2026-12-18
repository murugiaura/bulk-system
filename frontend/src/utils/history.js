export const messageStatusLabels = {
  completed: "Completed",
  sending: "Sending",
  queued: "Queued",
  failed: "Failed",
};

export const recipientStatusLabels = {
  queued: "Queued",
  submitted: "Accepted",
  delivered: "Delivered",
  failed: "Failed",
};

export function formatDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

// For a full timestamp such as a contact's date_added: "5 Dec"
export function formatShortDate(iso) {
  return new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" });
}

// For a plain calendar date such as "2026-12-15": "15 Dec"
export function formatCalendarDay(isoDate) {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString([], { day: "numeric", month: "short" });
}