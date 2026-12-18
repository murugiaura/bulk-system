import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Send, Info, AlertCircle } from "lucide-react";
import { getContactSummary } from "../services/contactsApi";
import { previewMessage, sendMessage, getMessageReport } from "../services/composeApi";
import { analyzeSms } from "../utils/sms";
import { validateCompose } from "../utils/composeValidation";
import RecipientSelector from "../components/compose/RecipientSelector";
import MessageEditor from "../components/compose/MessageEditor";
import ConfirmSendModal from "../components/compose/ConfirmSendModal";
import "../styles/ComposeMessage.css";


export default function ComposeMessage() {
  const location = useLocation();

  // ---------- Recipients ----------
  const [selected, setSelected] = useState(() => {
    const fromContacts = location.state?.recipients ?? [];
    return new Map(fromContacts.map((c) => [c.id, c]));
  });
  const [allSelected, setAllSelected] = useState(false);
  const [totalContacts, setTotalContacts] = useState(null);

  // ---------- Message ----------
  const [message, setMessage] = useState("");
  const analysis = useMemo(() => analyzeSms(message), [message]);

  // ---------- Validation ----------
  const [checking, setChecking] = useState(false);
  const [serverErrors, setServerErrors] = useState([]);
  const [preview, setPreview] = useState(null); // server-checked summary
  const [sending, setSending] = useState(false);
  const [sendResult, setSendResult] = useState(null);
  const [sendError, setSendError] = useState("");
  const [pollError, setPollError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getContactSummary()
      .then((data) => {
        if (!cancelled) setTotalContacts(data.total);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  // Old server errors no longer apply once the user changes something
  useEffect(() => {
    setServerErrors([]);
  }, [message, selected, allSelected]);

  const toggleRecipient = (contact) => {
    setSelected((prev) => {
      const next = new Map(prev);
      if (next.has(contact.id)) {
        next.delete(contact.id);
      } else {
        next.set(contact.id, contact);
      }
      return next;
    });
  };

  const removeRecipient = (id) => {
    setSelected((prev) => {
      const next = new Map(prev);
      next.delete(id);
      return next;
    });
  };

  const clearRecipients = () => {
    setSelected(new Map());
    setAllSelected(false);
  };

  // ---------- Summary ----------
  const recipientCount = allSelected ? totalContacts ?? 0 : selected.size;
  const totalUnits = recipientCount * analysis.segments;
  const localErrors = validateCompose({ recipientCount, message, analysis });
  const issues = [...localErrors, ...serverErrors];

  const summaryRows = [
    { label: "Recipients", value: recipientCount.toLocaleString() },
    { label: "Characters", value: analysis.characters.toLocaleString() },
    { label: "Encoding", value: analysis.encoding },
    { label: "SMS per recipient", value: String(analysis.segments) },
    { label: "Total SMS units", value: totalUnits.toLocaleString() },
  ];

  // ---------- Send button: ask the server to check everything ----------
  const handleSendClick = async () => {
    if (localErrors.length > 0) return;
    setChecking(true);
    setServerErrors([]);
    try {
      const result = await previewMessage({
        allContacts: allSelected,
        contactIds: Array.from(selected.keys()),
        message,
      });
      if (result.is_valid) {
        setPreview(result);
      } else {
        setServerErrors(Object.values(result.errors));
      }
    } catch (err) {
      setServerErrors([err.message]);
    } finally {
      setChecking(false);
    }
  };
    // While a message is still sending, ask the server for its status every 2 seconds
  const reportId = sendResult?.id;
  const reportStatus = sendResult?.status;

  useEffect(() => {
    if (!reportId || (reportStatus !== "queued" && reportStatus !== "sending")) return;

    const timer = setInterval(async () => {
      try {
        setSendResult(await getMessageReport(reportId));
        setPollError(false);
      } catch {
        setPollError(true);
      }
    }, 2000);

    return () => clearInterval(timer); // stops when the status changes or the window closes
  }, [reportId, reportStatus]);

  const refreshReport = async () => {
    if (!sendResult) return;
    try {
      setSendResult(await getMessageReport(sendResult.id));
      setPollError(false);
    } catch {
      setPollError(true);
    }
  };
    const handleConfirmSend = async () => {
    setSending(true);
    setSendError("");
    try {
      const report = await sendMessage({
        allContacts: allSelected,
        contactIds: Array.from(selected.keys()),
        message,
      });
      setSendResult(report);
    } catch (err) {
      setSendError(err.message);
    } finally {
      setSending(false);
    }
  };

  const closeSendModal = () => {
    if (sending) return;
    // If anything was (or may still be) accepted, clear the form so it can't be sent twice
    if (sendResult && sendResult.counts.failed < sendResult.recipient_count) {
      setMessage("");
      clearRecipients();
    }
    setPreview(null);
    setSendResult(null);
    setSendError("");
    setPollError(false);
  };

  return (
    <div className="compose-page">
      {/* ---------- Header ---------- */}
            <div className="compose-header compose-header-row">
        <div>
          <h1>Compose Message</h1>
          <p className="compose-subtitle">
            Choose your recipients, write your message and send it as SMS.
          </p>
        </div>
        <Link to="/messages" className="compose-btn-outline compose-link-as-button">
          Message history
        </Link>
      </div>

      <div className="compose-grid">
        {/* ---------- Left column ---------- */}
        <div className="compose-main">
          <RecipientSelector
            selected={selected}
            allSelected={allSelected}
            totalContacts={totalContacts}
            onToggle={toggleRecipient}
            onRemove={removeRecipient}
            onClear={clearRecipients}
            onSelectAll={setAllSelected}
          />

          <MessageEditor message={message} onChange={setMessage} analysis={analysis} />
        </div>

        {/* ---------- Right column: summary ---------- */}
        <aside className="compose-card compose-summary">
          <div className="compose-card-header">
            <div className="compose-card-title">
              <h2>Summary</h2>
            </div>
          </div>

          <dl className="summary-list">
            {summaryRows.map((item) => (
              <div key={item.label} className="summary-row">
                <dt>{item.label}</dt>
                <dd>{item.value}</dd>
              </div>
            ))}
          </dl>

          {issues.length > 0 ? (
            <div className="summary-issues">
              <p className="compose-label">
                <AlertCircle size={16} />
                Before you can send:
              </p>
              <ul className="issue-list">
                {issues.map((issue) => (
                  <li key={issue}>{issue}</li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="summary-note">
              <Info size={16} />
              <span>
                SMS units are an estimate. Final cost is confirmed by the SMS provider.
              </span>
            </div>
          )}

          <button
            className="compose-send-btn"
            onClick={handleSendClick}
            disabled={localErrors.length > 0 || checking}
          >
            <Send size={18} />
            {checking ? "Checking..." : "Send Message"}
          </button>
        </aside>
      </div>
        <ConfirmSendModal
        preview={preview}
        sending={sending}
        result={sendResult}
        error={sendError}
        pollError={pollError}
        onCancel={closeSendModal}
        onConfirm={handleConfirmSend}
        onRefresh={refreshReport}
        onDone={closeSendModal}
      />
    </div>
  );
}