import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Search, RefreshCw, ChevronLeft, ChevronRight, AlertTriangle,Download,RotateCw } from "lucide-react";
import {
  getMessageDetail,
  getMessageRecipients,
  downloadRecipientReport,
  retryMessage,
} from "../services/composeApi";
import DeliveryBar from "../components/history/DeliveryBar";
import { messageStatusLabels, recipientStatusLabels, formatDate } from "../utils/history";
import "../styles/MessageHistory.css";

const PAGE_SIZE = 20;

export default function MessageDetail() {
  const { id } = useParams();

  // ---------- The message ----------
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState("");

  // ---------- Its recipients ----------
  const [searchTerm, setSearchTerm] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [recipients, setRecipients] = useState([]);
  const [recipientCount, setRecipientCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const [actionError, setActionError] = useState("");
  const [confirmingRetry, setConfirmingRetry] = useState(false);
  const [retrying, setRetrying] = useState(false);

  // Load the message
  useEffect(() => {
    let cancelled = false;
    getMessageDetail(id)
      .then((data) => {
        if (!cancelled) {
          setDetail(data);
          setDetailError("");
        }
      })
      .catch((err) => {
        if (!cancelled) setDetailError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [id, reloadKey]);

  // Wait until the user stops typing, then search from page 1
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
      setPage(1);
    }, 400);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Load a page of recipients
  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setLoadError("");
      try {
        const data = await getMessageRecipients(id, {
          page,
          pageSize: PAGE_SIZE,
          search: debouncedSearch,
          status,
        });
        if (!cancelled) {
          setRecipients(data.recipients);
          setRecipientCount(data.count);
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
  }, [id, page, debouncedSearch, status, reloadKey]);

  // While the message is still sending, refresh quietly every 5 seconds
  const isActive = detail && (detail.status === "sending" || detail.status === "queued");

  useEffect(() => {
    if (!isActive) return;

    const timer = setInterval(async () => {
      try {
        const [d, r] = await Promise.all([
          getMessageDetail(id),
          getMessageRecipients(id, { page, pageSize: PAGE_SIZE, search: debouncedSearch, status }),
        ]);
        setDetail(d);
        setRecipients(r.recipients);
        setRecipientCount(r.count);
      } catch {
        // keep what is on screen and try again next time
      }
    }, 5000);

    return () => clearInterval(timer);
  }, [isActive, id, page, debouncedSearch, status]);

  const changeStatus = (value) => {
    setStatus(value);
    setPage(1);
  };

    const handleDownload = async () => {
    setDownloading(true);
    setActionError("");
    try {
      await downloadRecipientReport(id, { search: debouncedSearch, status });
    } catch (err) {
      setActionError(err.message);
    } finally {
      setDownloading(false);
    }
  };

  const handleRetry = async () => {
    setRetrying(true);
    setActionError("");
    try {
      await retryMessage(id);
      setConfirmingRetry(false);
      setReloadKey((k) => k + 1); // show the new status straight away
    } catch (err) {
      setActionError(err.message);
      setConfirmingRetry(false);
    } finally {
      setRetrying(false);
    }
  };

  // ---------- Not found / error / loading ----------
  if (detailError) {
    const notFound = /no message/i.test(detailError);
    return (
      <div className="history-page">
        <Link to="/history" className="detail-back">
          <ArrowLeft size={16} /> Message history
        </Link>
        <div className="history-card detail-error">
          <AlertTriangle size={20} />
          {notFound ? "This message could not be found." : detailError}
        </div>
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="history-page">
        <p className="detail-loading">Loading message...</p>
      </div>
    );
  }

  // ---------- Values for display ----------
  const { counts } = detail;
  const total = detail.recipients;
  const deliveryRate = total > 0 ? Math.round((counts.delivered / total) * 100) : 0;
  const unitsAccepted = (counts.submitted + counts.delivered) * detail.segments;
  const totalPages = Math.max(1, Math.ceil(recipientCount / PAGE_SIZE));
  const firstShown = recipientCount === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const lastShown = Math.min(page * PAGE_SIZE, recipientCount);
  const firstLoad = loading && recipients.length === 0;
  const isFiltering = debouncedSearch !== "" || status !== "";

  const tiles = [
    { key: "delivered", label: "Delivered", value: counts.delivered },
    { key: "submitted", label: "Accepted, awaiting confirmation", value: counts.submitted },
    { key: "failed", label: "Failed", value: counts.failed },
    { key: "queued", label: "Not sent yet", value: counts.queued },
  ];

  const facts = [
    { label: "Sent", value: formatDate(detail.createdAt) },
    { label: "Sent by", value: detail.sentBy || "—" },
    { label: "Encoding", value: detail.encoding },
    { label: "SMS per recipient", value: detail.segments },
    { label: "SMS units accepted", value: unitsAccepted.toLocaleString() },
  ];

  return (
    <div className="history-page">
      {/* ---------- Header ---------- */}
      <Link to="/history" className="detail-back">
        <ArrowLeft size={16} /> Message history
      </Link>

      <div className="history-header">
        <div className="detail-title">
          <h1>Message #{detail.id}</h1>
          <span className={`history-badge ${detail.status}`}>{messageStatusLabels[detail.status]}</span>
        </div>
                <div className="detail-actions">
          <button
            className="history-btn-outline"
            onClick={handleDownload}
            disabled={downloading}
            title="Downloads the recipients matching the current search and filter"
          >
            <Download size={16} />
            {downloading ? "Preparing..." : "Download CSV"}
          </button>
          <button className="history-btn-outline" onClick={() => setReloadKey((k) => k + 1)}>
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>
      </div>

      {detail.error && <div className="detail-alert">{detail.error}</div>}
            {actionError && <div className="detail-alert">{actionError}</div>}

      {detail.retryableCount > 0 && !isActive && (
        <div className="detail-retry">
          <div>
            <strong>
              {detail.retryableCount.toLocaleString()} recipient
              {detail.retryableCount === 1 ? "" : "s"} never received this message.
            </strong>
            <p>
              The provider did not accept them (for example, because your SMS credit ran out),
              so sending again cannot create duplicates.
            </p>
          </div>

          {confirmingRetry ? (
            <div className="detail-retry-actions">
              <button className="history-btn-primary" onClick={handleRetry} disabled={retrying}>
                <RotateCw size={16} />
                {retrying ? "Sending..." : "Yes, send now"}
              </button>
              <button
                className="history-btn-outline"
                onClick={() => setConfirmingRetry(false)}
                disabled={retrying}
              >
                Cancel
              </button>
            </div>
          ) : (
            <button className="history-btn-primary" onClick={() => setConfirmingRetry(true)}>
              <RotateCw size={16} />
              Retry {detail.retryableCount.toLocaleString()}
            </button>
          )}
        </div>
      )}

      <div className="detail-grid">
        {/* ---------- The message ---------- */}
        <section className="detail-card">
          <h2>Message</h2>
          <p className="detail-body">{detail.body}</p>
          <dl className="detail-facts">
            {facts.map((f) => (
              <div key={f.label}>
                <dt>{f.label}</dt>
                <dd>{f.value}</dd>
              </div>
            ))}
          </dl>
        </section>

        {/* ---------- Delivery results ---------- */}
        <section className="detail-card">
          <h2>Delivery</h2>
          <DeliveryBar counts={counts} total={total} showText={false} />
          <p className="detail-rate">
            <strong>{deliveryRate}%</strong> of {total.toLocaleString()} recipients confirmed delivered
          </p>

          <div className="stat-tiles">
            {tiles.map((t) => (
              <div key={t.key} className="stat-tile">
                <span className={`dot ${t.key}`} />
                <span className="stat-tile-value">{t.value.toLocaleString()}</span>
                <span className="stat-tile-label">{t.label}</span>
              </div>
            ))}
          </div>

          {detail.failureSummary.length > 0 && (
            <div className="reasons">
              <p className="reasons-title">Why messages failed</p>
              <ul>
                {detail.failureSummary.map((g) => (
                  <li key={g.reason}>
                    <strong>{g.count.toLocaleString()}</strong> × {g.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      </div>

      {/* ---------- Recipients ---------- */}
      <div className="history-table-card">
        <div className="history-toolbar">
          <div className="history-search">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search recipients by name or phone..."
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
            <option value="">All recipients</option>
            <option value="delivered">Delivered</option>
            <option value="submitted">Accepted, awaiting confirmation</option>
            <option value="failed">Failed</option>
            <option value="queued">Not sent yet</option>
          </select>
        </div>

        <div className={`history-table-wrapper ${loading && !firstLoad ? "is-refreshing" : ""}`}>
          <table className="history-table recipients-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Phone</th>
                <th>Status</th>
                <th>Details</th>
                <th>Cost</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {firstLoad && (
                <tr>
                  <td colSpan={6} className="history-status-row">Loading recipients...</td>
                </tr>
              )}

              {!loading && loadError && (
                <tr>
                  <td colSpan={6} className="history-status-row is-error">{loadError}</td>
                </tr>
              )}

              {!loading && !loadError && recipients.length === 0 && (
                <tr>
                  <td colSpan={6} className="history-status-row">
                    {isFiltering ? "No recipients match your search or filter." : "This message has no recipients."}
                  </td>
                </tr>
              )}

              {!loadError &&
                recipients.map((r) => (
                  <tr key={r.id}>
                    <td className="recipient-name">{r.name}</td>
                    <td>{r.phone}</td>
                    <td>
                      <span className={`history-badge ${r.status}`}>{recipientStatusLabels[r.status]}</span>
                    </td>
                    <td className="recipient-details">
                      {r.failureReason || r.providerStatus || "—"}
                    </td>
                    <td>{r.cost || "—"}</td>
                    <td className="history-date">{formatDate(r.deliveredAt || r.submittedAt)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        {recipientCount > 0 && !loadError && (
          <div className="history-pagination">
            <span className="history-pagination-info">
              Showing {firstShown}–{lastShown} of {recipientCount.toLocaleString()} recipients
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