import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Search,
  Plus,
  MessageSquare,
  Users,
  CheckCircle,
  XCircle,
  Eye,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { getMessageHistory, getHistorySummary } from "../services/composeApi";
import "../styles/MessageHistory.css";
import DeliveryBar from "../components/history/DeliveryBar";
import { messageStatusLabels, formatDate } from "../utils/history";

const PAGE_SIZE = 10;





// Green = delivered, blue = accepted but not confirmed yet, red = failed.
// Whatever is left over (still queued) stays grey.


export default function MessageHistory() {
  // ---------- Filters and pagination ----------
  const [searchTerm, setSearchTerm] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [status, setStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);

  // ---------- Data ----------
  const [messages, setMessages] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [summary, setSummary] = useState(null);
  const [summaryError, setSummaryError] = useState(false);

  const dateError = dateFrom && dateTo && dateFrom > dateTo;
  const filters = { search: debouncedSearch, status, dateFrom, dateTo };

  // Wait until the user stops typing, then search from page 1
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
      setPage(1);
    }, 400);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Load the current page whenever the page or a filter changes
  useEffect(() => {
    if (dateError) return;
    let cancelled = false;

    async function load() {
      setLoading(true);
      setLoadError("");
      try {
        const data = await getMessageHistory({ page, pageSize: PAGE_SIZE, ...filters });
        if (!cancelled) {
          setMessages(data.messages);
          setTotalCount(data.count);
        }
      } catch (err) {
        if (!cancelled) setLoadError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, debouncedSearch, status, dateFrom, dateTo]);

  // The summary cards depend on the filters, but not on the page
  useEffect(() => {
    if (dateError) return;
    let cancelled = false;

    getHistorySummary(filters)
      .then((data) => {
        if (!cancelled) {
          setSummary(data);
          setSummaryError(false);
        }
      })
      .catch(() => {
        if (!cancelled) setSummaryError(true);
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch, status, dateFrom, dateTo]);

  // If any message on this page is still sending, refresh quietly every 5 seconds
  const hasActive = messages.some((m) => m.status === "sending" || m.status === "queued");

  useEffect(() => {
    if (!hasActive || dateError) return;

    const timer = setInterval(async () => {
      try {
        const [list, stats] = await Promise.all([
          getMessageHistory({ page, pageSize: PAGE_SIZE, ...filters }),
          getHistorySummary(filters),
        ]);
        setMessages(list.messages);
        setTotalCount(list.count);
        setSummary(stats);
      } catch {
        // keep what is on screen and try again next time
      }
    }, 5000);

    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasActive, page, debouncedSearch, status, dateFrom, dateTo]);

  // ---------- Filter actions ----------
  const changeStatus = (value) => {
    setStatus(value);
    setPage(1);
  };
  const changeDateFrom = (value) => {
    setDateFrom(value);
    setPage(1);
  };
  const changeDateTo = (value) => {
    setDateTo(value);
    setPage(1);
  };
  const clearFilters = () => {
    setSearchTerm("");
    setDebouncedSearch("");
    setStatus("");
    setDateFrom("");
    setDateTo("");
    setPage(1);
  };

  // ---------- Values for display ----------
  const isFiltering = debouncedSearch !== "" || status !== "" || dateFrom !== "" || dateTo !== "";
  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
  const firstShown = totalCount === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const lastShown = Math.min(page * PAGE_SIZE, totalCount);
  const firstLoad = loading && messages.length === 0;

  const deliveryRate =
    summary && summary.recipients > 0
      ? Math.round((summary.delivered / summary.recipients) * 100)
      : null;

  const summaryCards = [
    { label: "Messages sent", value: summary?.messages, icon: MessageSquare, variant: "navy" },
    { label: "Recipients messaged", value: summary?.recipients, icon: Users, variant: "blue" },
    {
      label: "Delivered",
      value: summary?.delivered,
      sub: deliveryRate !== null ? `${deliveryRate}% of recipients` : null,
      icon: CheckCircle,
      variant: "green",
    },
    { label: "Failed", value: summary?.failed, icon: XCircle, variant: "red" },
  ];

  return (
    <div className="history-page">
      {/* ---------- Header ---------- */}
      <div className="history-header">
        <div>
          <h1>Message History</h1>
          <p className="history-subtitle">
            Every message you have sent, with delivery results for each recipient.
          </p>
        </div>
        <Link to="/compose" className="history-btn-primary">
          <Plus size={18} />
          New Message
        </Link>
      </div>

      {/* ---------- Summary cards ---------- */}
      <div className="history-summary">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="history-card">
              <div className={`history-icon ${card.variant}`}>
                <Icon size={22} />
              </div>
              <div>
                <p className="history-card-label">{card.label}</p>
                <p
                  className="history-card-value"
                  title={summaryError ? "Could not load totals" : undefined}
                >
                  {summaryError ? "—" : summary ? card.value.toLocaleString() : "…"}
                </p>
                {card.sub && !summaryError && <p className="history-card-sub">{card.sub}</p>}
              </div>
            </div>
          );
        })}
      </div>

      {/* ---------- Table container ---------- */}
      <div className="history-table-card">
        <div className="history-toolbar">
          <div className="history-search">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search message text..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>

          <select
            className="history-select"
            aria-label="Filter by status"
            value={status}
            onChange={(e) => changeStatus(e.target.value)}
          >
            <option value="">All statuses</option>
            <option value="completed">Completed</option>
            <option value="sending">Sending</option>
            <option value="queued">Queued</option>
            <option value="failed">Failed</option>
          </select>

          <label className="history-date-field">
            From
            <input type="date" value={dateFrom} onChange={(e) => changeDateFrom(e.target.value)} />
          </label>
          <label className="history-date-field">
            To
            <input type="date" value={dateTo} onChange={(e) => changeDateTo(e.target.value)} />
          </label>

          {dateError && (
            <p className="history-field-error">The start date must not be after the end date.</p>
          )}
        </div>

        <div className="history-legend">
          <span><i className="dot delivered" /> Delivered</span>
          <span><i className="dot submitted" /> Accepted, awaiting confirmation</span>
          <span><i className="dot failed" /> Failed</span>
          <span><i className="dot queued" /> Not sent yet</span>
        </div>

        <div className={`history-table-wrapper ${loading && !firstLoad ? "is-refreshing" : ""}`}>
          <table className="history-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Message</th>
                <th>Recipients</th>
                <th>Delivery</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {firstLoad && (
                <tr>
                  <td colSpan={6} className="history-status-row">Loading messages...</td>
                </tr>
              )}

              {!loading && loadError && (
                <tr>
                  <td colSpan={6} className="history-status-row is-error">{loadError}</td>
                </tr>
              )}

              {!loading && !loadError && messages.length === 0 && (
                <tr>
                  <td colSpan={6} className="history-status-row">
                    {isFiltering ? (
                      <>
                        No messages match your filters.
                        <button className="history-clear" onClick={clearFilters}>
                          Clear filters
                        </button>
                      </>
                    ) : (
                      <>
                        No messages yet. <Link to="/compose">Send your first message</Link>.
                      </>
                    )}
                  </td>
                </tr>
              )}

              {!loadError &&
                messages.map((m) => (
                  <tr key={m.id}>
                    <td className="history-date">{formatDate(m.createdAt)}</td>
                    <td>
                      <p className="history-body">{m.body}</p>
                      <span className="history-meta">
                        {m.encoding} · {m.segments} SMS per recipient
                        {m.sentBy ? ` · sent by ${m.sentBy}` : ""}
                      </span>
                      {m.status === "failed" && m.error && (
                        <p className="history-error-text">{m.error}</p>
                      )}
                    </td>
                    <td>{m.recipients.toLocaleString()}</td>
                    <td>
                      <DeliveryBar counts={m.counts} total={m.recipients} />
                    </td>
                    <td>
                     <span className={`history-badge ${m.status}`}>{messageStatusLabels[m.status]}</span>
                   </td>
                    <td>
                                           <Link to={`/history/${m.id}`} className="history-btn-outline history-link">
                        <Eye size={16} />
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        {/* ---------- Pagination ---------- */}
        {totalCount > 0 && !loadError && (
          <div className="history-pagination">
            <span className="history-pagination-info">
              Showing {firstShown}–{lastShown} of {totalCount.toLocaleString()} messages
            </span>
            <div className="history-pagination-controls">
              <button
                className="history-btn-outline history-btn-small"
                onClick={() => setPage((p) => p - 1)}
                disabled={page === 1 || loading}
              >
                <ChevronLeft size={16} />
                Previous
              </button>
              <span>
                Page {page} of {totalPages}
              </span>
              <button
                className="history-btn-outline history-btn-small"
                onClick={() => setPage((p) => p + 1)}
                disabled={page >= totalPages || loading}
              >
                Next
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}