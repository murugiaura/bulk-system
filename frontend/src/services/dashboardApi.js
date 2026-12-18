import { request, handleResponse } from "./contactsApi";

const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api") + "/dashboard/";

const toMessage = (m) => ({
  id: m.id,
  body: m.body,
  createdAt: m.created_at,
  status: m.status,
  recipients: m.recipient_count,
  counts: m.counts,
});

const toContact = (c) => ({
  id: c.id,
  name: c.name,
  phone: c.phone,
  source: c.source,
  dateAdded: c.date_added,
});

// Converts Django's format into the format the dashboard page uses
export async function getDashboard(days = 30) {
  const d = await handleResponse(await request(`${API_URL}?days=${days}`));
  return {
    rangeDays: d.range_days,
    contacts: {
      total: d.contacts.total,
      manual: d.contacts.manual,
      imported: d.contacts.imported,
      newLast7Days: d.contacts.new_last_7_days,
    },
    messages: {
      count: d.messages.count,
      recipients: d.messages.recipients,
      delivered: d.messages.delivered,
      submitted: d.messages.submitted,
      failed: d.messages.failed,
      queued: d.messages.queued,
      deliveryRate: d.messages.delivery_rate, // 0 to 1, or null when there is nothing to measure
    },
    activity: d.activity,
    recentMessages: d.recent_messages.map(toMessage),
    recentContacts: d.recent_contacts.map(toContact),
    system: {
      providerName: d.system.provider_name,
      isAfricasTalking: d.system.provider === "africastalking",
      sandbox: d.system.sandbox,
      backgroundSending: d.system.background_sending,
      deliveryReports: d.system.delivery_reports,
      senderId: d.system.sender_id,
    },
  };
}
