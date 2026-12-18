import { request, handleResponse } from "./contactsApi";

const API_URL = "http://127.0.0.1:8000/api/compose/";

export async function previewMessage({ allContacts, contactIds, message }) {
  const res = await request(`${API_URL}preview/`, {
    method: "POST",
    body: JSON.stringify({
      all_contacts: allContacts,
      contact_ids: allContacts ? [] : contactIds,
      message,
    }),
  });
  return handleResponse(res); // { is_valid, errors, summary }
}

export async function sendMessage({ allContacts, contactIds, message }) {
  const res = await request(`${API_URL}send/`, {
    method: "POST",
    body: JSON.stringify({
      all_contacts: allContacts,
      contact_ids: allContacts ? [] : contactIds,
      message,
    }),
  });
  return handleResponse(res); // the message report
}

export async function getMessageReport(id) {
  return handleResponse(await request(`${API_URL}messages/${id}/`));

}

// Turns the history filters into URL parameters, leaving out empty ones
function historyParams({ search = "", status = "", dateFrom = "", dateTo = "" }) {
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (status) params.set("status", status);
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);
  return params;
}

// Converts Django's format into the format our history table uses
function toHistoryMessage(m) {
  return {
    id: m.id,
    createdAt: m.created_at,
    body: m.body,
    encoding: m.encoding,
    segments: m.segments,
    recipients: m.recipient_count,
    counts: m.counts,
    status: m.status,
    error: m.error,
    sentBy: m.sent_by,
  };
}

export async function getMessageHistory({ page = 1, pageSize = 10, ...filters } = {}) {
  const params = historyParams(filters);
  params.set("page", page);
  params.set("page_size", pageSize);

  const data = await handleResponse(await request(`${API_URL}history/?${params}`));
  return { messages: data.results.map(toHistoryMessage), count: data.count };
}

export async function getHistorySummary(filters = {}) {
  return handleResponse(await request(`${API_URL}history/summary/?${historyParams(filters)}`));
}

function toRecipient(r) {
  return {
    id: r.id,
    name: r.name,
    phone: r.phone,
    status: r.status,
    providerStatus: r.provider_status,
    failureReason: r.failure_reason,
    cost: r.cost,
    submittedAt: r.submitted_at,
    deliveredAt: r.delivered_at,
  };
}

export async function getMessageDetail(id) {
  const m = await handleResponse(await request(`${API_URL}history/${id}/`));
    return {
    ...toHistoryMessage(m),
    completedAt: m.completed_at,
    failureSummary: m.failure_summary,
    retryableCount: m.retryable_count,
  };
}

export async function getMessageRecipients(id, { page = 1, pageSize = 20, search = "", status = "" } = {}) {
  const params = new URLSearchParams({ page, page_size: pageSize });
  if (search) params.set("search", search);
  if (status) params.set("status", status);

  const data = await handleResponse(
    await request(`${API_URL}history/${id}/recipients/?${params}`)
  );
  return { recipients: data.results.map(toRecipient), count: data.count };
}
export async function downloadRecipientReport(id, { search = "", status = "" } = {}) {
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (status) params.set("status", status);

  const res = await request(`${API_URL}history/${id}/export/?${params}`);
  if (!res.ok) throw new Error("Could not download the report. Please try again.");

  // Turn the response into a file and click a hidden link to save it
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `message-${id}-recipients.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function retryMessage(id) {
  return handleResponse(await request(`${API_URL}history/${id}/retry/`, { method: "POST" }));
}