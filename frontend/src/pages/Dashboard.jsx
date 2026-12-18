import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Users,
  MessageSquare,
  Send,
  CheckCircle,
  Plus,
  UserPlus,
  ArrowRight,
  Server,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import ActivityChart from "../components/dashboard/ActivityChart";
import DeliveryDonut from "../components/dashboard/DeliveryDonut";
import { getDashboard } from "../services/dashboardApi";
import { messageStatusLabels, formatDate, formatShortDate } from "../utils/history";
import "../styles/Dashboard.css";

const RANGES = [7, 30, 90];
const DEFAULT_RANGE = 30;
const RANGE_KEY = "dashboardRange";
const REFRESH_MS = 60000; // normal refresh
const ACTIVE_REFRESH_MS = 10000; // while a message is sending

function loadSavedRange() {
  try {
    const saved = Number(localStorage.getItem(RANGE_KEY));
    return RANGES.includes(saved) ? saved : DEFAULT_RANGE;
  } catch {
    return DEFAULT_RANGE; // storage can be blocked; just use the default
  }
}

function saveRange(value) {
  try {
    localStorage.setItem(RANGE_KEY, String(value));
  } catch {
    // not saving the choice is harmless
  }
}

const clockTime = (date) => date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const percent = (part, whole) => (whole > 0 ? Math.round((part / whole) * 100) : null);

// Turns the configuration facts from the server into readable status rows
function statusRows(system) {
  let reports = "Token set";
  let reportsState = "ok";
  if (!system.deliveryReports) {
    reportsState = "warn";
    reports = system.isAfricasTalking ? "Not set up" : "Not available for this provider";
  }

  return [
    { label: "SMS provider", value: system.providerName, state: "ok" },
    system.sandbox
      ? { label: "Mode", value: "Sandbox (test only)", state: "warn" }
      : { label: "Mode", value: "Live", state: "ok" },
    system.senderId
      ? { label: "Sender ID", value: "Set", state: "ok" }
      : { label: "Sender ID", value: "Not set (default sender)", state: "warn" },
    system.backgroundSending
      ? { label: "Background sending", value: "On", state: "ok" }
      : { label: "Background sending", value: "Off (sends run immediately)", state: "warn" },
    { label: "Delivery reports", value: reports, state: reportsState },
  ];
}

function DashboardSkeleton() {
  return (
    <div className="dash-skeleton" aria-busy="true" aria-label="Loading dashboard">
      <div className="dash-skel-stats">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="dash-skel-block" />
        ))}
      </div>
      <div className="dash-skel-block dash-skel-wide" />
      <div className="dash-skel-block dash-skel-wide" />
    </div>
  );
}

export default function Dashboard() {
  const [days, setDays] = useState(loadSavedRange);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState(null);

  const latestRequest = useRef(0); // each request gets a number; only the newest may update the page
  const lastLoaded = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setRefreshing(true);
    try {
      const result = await getDashboard(days);
      if (requestId !== latestRequest.current) return; // a newer request has taken over
      setData(result);
      setError("");
      setRefreshFailed(false);
      setUpdatedAt(new Date());
      lastLoaded.current = Date.now();
    } catch (err) {
      if (requestId !== latestRequest.current) return;
      setError(err.message);
      setRefreshFailed(true); // old data, if any, stays on screen
    } finally {
      if (requestId === latestRequest.current) setRefreshing(false);
    }
  }, [days]);

  // Load on the first visit, and again whenever the range changes
  useEffect(() => {
    load();
  }, [load]);

  // Refresh automatically: faster while a message is still sending
  const hasData = data !== null;
  const hasActive =
    hasData && data.recentMessages.some((m) => m.status === "sending" || m.status === "queued");

  useEffect(() => {
    if (!hasData) return;
    const interval = hasActive ? ACTIVE_REFRESH_MS : REFRESH_MS;

    const timer = setInterval(() => {
      if (!document.hidden) load(); // never refresh a tab nobody is looking at
    }, interval);

    // When the user comes back to the tab, refresh straight away if the data is stale
    const onVisible = () => {
      if (!document.hidden && Date.now() - lastLoaded.current >= interval) load();
    };
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [hasData, hasActive, load]);

  const chooseRange = (value) => {
    if (value === days) return;
    setDays(value);
    saveRange(value);
  };

  const switching = data !== null && data.rangeDays !== days; // old range still showing, new one loading

  return (
    <div className="dash-page">
      {/* ---------- Header ---------- */}
      <div className="dash-header">
        <div>
          <h1>Dashboard</h1>
          <p className="dash-subtitle">An overview of your contacts and messaging.</p>
        </div>
        <div className="dash-actions">
          <Link to="/contacts" className="dash-btn-outline">
            <UserPlus size={18} />
            Add Contact
          </Link>
          <Link to="/compose" className="dash-btn-primary">
            <Plus size={18} />
            New Message
          </Link>
        </div>
      </div>

      {/* ---------- Range and refresh ---------- */}
      <div className="dash-toolbar">
        <div className="dash-range-picker" role="group" aria-label="Time range">
          {RANGES.map((r) => (
            <button
              key={r}
              className={r === days ? "is-active" : ""}
              aria-pressed={r === days}
              onClick={() => chooseRange(r)}
            >
              {r} days
            </button>
          ))}
        </div>

        <div className="dash-refresh">
          {updatedAt && <span className="dash-muted">Updated {clockTime(updatedAt)}</span>}
          <button className="dash-btn-outline dash-btn-small" onClick={load} disabled={refreshing}>
            <RefreshCw size={16} className={refreshing ? "dash-spin" : ""} />
            Refresh
          </button>
        </div>
      </div>

      {refreshFailed && data && (
        <div className="dash-notice" role="status">
          <AlertTriangle size={16} />
          Couldn't refresh the dashboard. Showing data from {clockTime(updatedAt)}. Trying again shortly.
        </div>
      )}

      {/* ---------- Error, loading, or the dashboard ---------- */}
      {error && !data && (
        <div className="dash-card dash-error" role="alert">
          <AlertTriangle size={20} />
          <p>{error}</p>
          <button className="dash-btn-outline" onClick={load}>
            Retry
          </button>
        </div>
      )}

      {!error && !data && <DashboardSkeleton />}

      {data && (
        <div className={`dash-content ${switching ? "is-switching" : ""}`}>
          <DashboardContent data={data} />
        </div>
      )}
    </div>
  );
}
function DashboardContent({ data }) {
  const { contacts, messages, activity, recentMessages, recentContacts, system } = data;
  const rate = messages.deliveryRate;
  const period = `in the last ${data.rangeDays} days`;

  const stats = [
    {
      label: "Total contacts",
      value: contacts.total.toLocaleString(),
      note:
        contacts.newLast7Days > 0
          ? `+${contacts.newLast7Days.toLocaleString()} in the last 7 days`
          : "none added in the last 7 days",
      icon: Users,
      variant: "navy",
    },
    { label: "Messages sent", value: messages.count.toLocaleString(), note: period, icon: MessageSquare, variant: "blue" },
    { label: "Recipients messaged", value: messages.recipients.toLocaleString(), note: period, icon: Send, variant: "amber" },
    {
      label: "Delivery rate",
      value: rate === null ? "—" : `${Math.round(rate * 100)}%`,
      note: rate === null ? "no messages in this period" : "of recipients confirmed",
      icon: CheckCircle,
      variant: "green",
    },
  ];

  

  return (
    <>
      {/* ---------- Summary cards ---------- */}
      <div className="dash-stats">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <div key={s.label} className="dash-card dash-stat">
              <div className={`dash-icon ${s.variant}`}>
                <Icon size={22} />
              </div>
              <div>
                <p className="dash-stat-label">{s.label}</p>
                <p className="dash-stat-value">{s.value}</p>
                <p className="dash-stat-note">{s.note}</p>
              </div>
            </div>
          );
        })}
      </div>
      {/* ---------- Activity and delivery ---------- */}
      <div className="dash-row dash-row-chart">
        <section className="dash-card">
          <div className="dash-card-header">
            <h2>Recipients messaged per day</h2>
            <span className="dash-range">Last {data.rangeDays} days</span>
          </div>
          <ActivityChart activity={activity} />
        </section>

        <section className="dash-card">
          <div className="dash-card-header">
            <h2>Delivery breakdown</h2>
            <span className="dash-range">Last {data.rangeDays} days</span>
          </div>
          <DeliveryDonut messages={messages} />
        </section>
      </div>

      {/* ---------- Recent activity ---------- */}
      <div className="dash-row dash-row-lists">
        <section className="dash-card">
          <div className="dash-card-header">
            <h2>Recent messages</h2>
            <Link to="/history" className="dash-link">
              View all <ArrowRight size={14} />
            </Link>
          </div>

          {recentMessages.length === 0 ? (
            <p className="dash-empty">
              No messages yet. <Link to="/compose">Send your first message</Link>.
            </p>
          ) : (
            <ul className="dash-list">
              {recentMessages.map((m) => {
                const delivered = percent(m.counts.delivered, m.recipients);
                return (
                  <li key={m.id}>
                    <Link to={`/history/${m.id}`} className="dash-list-item">
                      <div className="dash-list-main">
                        <p className="dash-clamp">{m.body}</p>
                        <span className="dash-muted">
                          {formatDate(m.createdAt)} · {m.recipients.toLocaleString()} recipients
                          {delivered !== null ? ` · ${delivered}% delivered` : ""}
                        </span>
                      </div>
                      <span className={`dash-badge ${m.status}`}>{messageStatusLabels[m.status]}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <div className="dash-column">
          <section className="dash-card">
            <div className="dash-card-header">
              <h2>Recently added contacts</h2>
              <Link to="/contacts" className="dash-link">
                View all <ArrowRight size={14} />
              </Link>
            </div>

            {recentContacts.length === 0 ? (
              <p className="dash-empty">
                No contacts yet. <Link to="/contacts">Add or import some</Link>.
              </p>
            ) : (
              <ul className="dash-list">
                {recentContacts.map((c) => (
                  <li key={c.id} className="dash-list-item dash-contact">
                    <div className="dash-list-main">
                      <p>{c.name}</p>
                      <span className="dash-muted">{c.phone}</span>
                    </div>
                    <div className="dash-contact-meta">
                      <span className={`dash-badge ${c.source}`}>
                        {c.source === "manual" ? "Manual" : "Imported"}
                      </span>
                      <span className="dash-muted">{formatShortDate(c.dateAdded)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="dash-card">
            <div className="dash-card-header">
              <h2>
                <Server size={16} /> System status
              </h2>
            </div>
            <dl className="dash-status">
              {statusRows(system).map((s) => (
                <div key={s.label}>
                  <dt>{s.label}</dt>
                  <dd>
                    <span className={`dash-state ${s.state}`} />
                    {s.value}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      </div>
    </>
  );
}