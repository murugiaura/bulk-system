import { refreshAccessToken, logout } from "./authApi";

const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api") + "/contacts/";

function authHeaders() {
  const token = localStorage.getItem("access");
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

 export async function request(url, options = {}) {
  let res = await fetch(url, { ...options, headers: authHeaders() });

  if (res.status === 401 && (await refreshAccessToken())) {
    res = await fetch(url, { ...options, headers: authHeaders() }); // retry once
  }
  if (res.status === 401) {
    logout();
    window.location.href = "/login"; // refresh failed: truly logged out
  }
  return res;
}

function toFrontend(contact) {
  return {
    id: contact.id,
    name: contact.name,
    phone: contact.phone,
    dateAdded: contact.date_added.slice(0, 10),
    source: contact.source === "imported" ? "Imported" : "Manual",
  };
}

 export async function handleResponse(res) {
  if (res.ok) return res.status === 204 ? null : res.json();

  let message = "Something went wrong. Please try again.";
  try {
    const data = await res.json();
    const firstError = Object.values(data)[0];
    message = Array.isArray(firstError) ? firstError[0] : data.detail || message;
  } catch {
    // no JSON body: keep the default message
  }
  if (res.status === 401) message = "Your session has expired. Please log in again.";
  throw new Error(message);
}

export async function getContacts({ page = 1, pageSize = 20, search = "", source = "" } = {}) {
  const params = new URLSearchParams({ page, page_size: pageSize });
  if (search) params.set("search", search);
  if (source) params.set("source", source);

  const data = await handleResponse(await request(`${API_URL}?${params}`));
  return {
    contacts: data.results.map(toFrontend),
    count: data.count, // total matching contacts across ALL pages
  };
}
export async function createContact({ name, phone }) {
  const res = await request(API_URL, {
    method: "POST",
    body: JSON.stringify({ name, phone, source: "manual" }),
  });
  return toFrontend(await handleResponse(res));
}

export async function updateContact(id, updates) {
  const res = await request(`${API_URL}${id}/`, {
    method: "PATCH",
    body: JSON.stringify(updates),
  });
  return toFrontend(await handleResponse(res));
}

export async function deleteContact(id) {
  await handleResponse(await request(`${API_URL}${id}/`, { method: "DELETE" }));
}


export async function importContacts(rows) {
  const res = await request(`${API_URL}import/`, {
    method: "POST",
    body: JSON.stringify({ contacts: rows }),
  });
  return handleResponse(res); // { imported, duplicates, invalid }
}

export async function getContactSummary() {
  return handleResponse(await request(`${API_URL}summary/`)); // { total, manual, imported }
}
