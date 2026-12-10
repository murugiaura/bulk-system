import { AlertTriangle, CheckCircle, Info, Loader, RefreshCw, XCircle } from "lucide-react";

export default function SendProgress({ report, pollError, onRefresh, onDone }) {
  const { counts } = report;
  const total = report.recipient_count;
  const inProgress = report.status === "queued" || report.status === "sending";
  const accepted = counts.submitted + counts.delivered;
  const percent = total ? Math.round((report.processed / total) * 100) : 0;

  let title = "Message not sent";
  let icon = <XCircle size={22} color="#dc2626" />;
  if (inProgress) {
    title = "Sending...";
    icon = <Loader size={22} color="#0b1f3a" className="spin" />;
  } else if (accepted > 0) {
    title = "Message submitted";
    icon = <CheckCircle size={22} color="#16a34a" />;
  }

  const rows = [
    { label: "Recipients", value: total },
    { label: "Accepted by provider", value: accepted },
    { label: "Delivered to phone", value: counts.delivered },
    { label: "Failed", value: counts.failed },
  ];
  if (inProgress) rows.push({ label: "Waiting to be sent", value: counts.queued });

  return (
    <div className="compose-modal-overlay">
      <div className="compose-modal">
        <h2 className="result-title">
          {icon}
          {title}
        </h2>

        {inProgress && (
          <>
            <div className="progress-bar">
              <div className="progress-fill" style={{ width: `${percent}%` }} />
            </div>
            <p className="compose-modal-text">
              {report.processed.toLocaleString()} of {total.toLocaleString()} processed ({percent}%)
            </p>
          </>
        )}

        {pollError && (
          <div className="message-warning">
            <AlertTriangle size={18} />
            <p>Lost connection to the server. Retrying... Sending continues in the background.</p>
          </div>
        )}

        <dl className="summary-list">
          {rows.map((row) => (
            <div key={row.label} className="summary-row">
              <dt>{row.label}</dt>
              <dd>{row.value.toLocaleString()}</dd>
            </div>
          ))}
        </dl>

        {report.error && (
          <div className="summary-issues">
            <p className="compose-label">{report.error}</p>
          </div>
        )}

        {report.failure_summary.length > 0 && (
          <div className="message-warning">
            <AlertTriangle size={18} />
            <div>
              <p>Why some messages were not sent:</p>
              <ul className="issue-list">
                {report.failure_summary.map((g) => (
                  <li key={g.reason}>
                    {g.count.toLocaleString()} × {g.reason}
                  </li>
                ))}
              </ul>
              {report.failures.length > 0 && (
                <>
                  <p className="failure-sample-title">Examples:</p>
                  <ul className="issue-list">
                    {report.failures.slice(0, 5).map((f) => (
                      <li key={f.phone}>
                        {f.name} ({f.phone})
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          </div>
        )}

        {!inProgress && accepted > counts.delivered && (
          <div className="compose-info">
            <Info size={16} />
            <span>
              “Accepted” means Africa’s Talking took the message. Phones confirm receipt a little
              later through delivery reports. Use Refresh to update.
            </span>
          </div>
        )}

        <div className="compose-modal-actions">
          <button className="compose-btn-outline refresh-btn" onClick={onRefresh}>
            <RefreshCw size={16} />
            Refresh
          </button>
          <button className="compose-send-btn compose-send-inline" onClick={onDone}>
            {inProgress ? "Close (sending continues)" : "Done"}
          </button>
        </div>
      </div>
    </div>
  );
}