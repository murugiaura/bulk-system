import { request, handleResponse } from "./contactsApi";

const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api") + "/compose/";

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
