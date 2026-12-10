import { AlertTriangle,Send} from "lucide-react";
import SendProgress from "./SendProgress";

export default function ConfirmSendModal({
  preview,
  sending,
  result,
  error,
  pollError,
  onCancel,
  onConfirm,
  onRefresh,
  onDone,
}) {
  if (!preview) return null;
  const s = preview.summary;

  // ---------- After sending: what the provider said ----------
    // ---------- After sending: live progress and results ----------
  if (result) {
    return (
      <SendProgress
        report={result}
        pollError={pollError}
        onRefresh={onRefresh}
        onDone={onDone}
      />
    );
  }
  // ---------- Before sending: review ----------
  const rows = [
    { label: "Recipients", value: s.recipient_count.toLocaleString() },
    { label: "Encoding", value: s.encoding },
    { label: "SMS per recipient", value: String(s.segments) },
    { label: "Total SMS units", value: s.total_units.toLocaleString() },
  ];

  return (
    <div className="compose-modal-overlay" onClick={sending ? undefined : onCancel}>
      <div className="compose-modal" onClick={(e) => e.stopPropagation()}>
        <h2>Confirm sending</h2>
        <p className="compose-modal-text">
          Checked by the server just now. Please review before sending.
        </p>

        <dl className="summary-list">
          {rows.map((row) => (
            <div key={row.label} className="summary-row">
              <dt>{row.label}</dt>
              <dd>{row.value}</dd>
            </div>
          ))}
        </dl>

        {s.missing_count > 0 && (
          <div className="message-warning">
            <AlertTriangle size={18} />
            <p>
              {s.missing_count} selected contact{s.missing_count === 1 ? " has" : "s have"} been
              deleted since you selected them and will be skipped.
            </p>
          </div>
        )}

        {s.invalid_count > 0 && (
          <div className="message-warning">
            <AlertTriangle size={18} />
            <div>
              <p>
                {s.invalid_count} contact{s.invalid_count === 1 ? " has" : "s have"} an invalid
                phone number and will be skipped:
              </p>
              <ul className="issue-list">
                {s.invalid_numbers.slice(0, 5).map((c) => (
                  <li key={c.id}>
                    {c.name} ({c.phone})
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {error && (
          <div className="summary-issues">
            <p className="compose-label">{error}</p>
          </div>
        )}

        <div className="compose-modal-actions">
          <button className="compose-btn-outline" onClick={onCancel} disabled={sending}>
            Cancel
          </button>
          <button
            className="compose-send-btn compose-send-inline"
            onClick={onConfirm}
            disabled={sending}
          >
            <Send size={18} />
            {sending ? "Sending..." : "Confirm and send"}
          </button>
        </div>
      </div>
    </div>
  );
}