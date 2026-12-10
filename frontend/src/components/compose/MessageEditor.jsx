import { MessageSquare, Smartphone, AlertTriangle } from "lucide-react";
import { hasReplaceableChars, replaceSmartChars, describeChar, MAX_SEGMENTS } from "../../utils/sms";

export default function MessageEditor({ message, onChange, analysis }) {
  const { encoding, characters, segments, remaining, perSegment, nonGsmChars } = analysis;
  const isUnicode = encoding === "Unicode";
  const canFix = isUnicode && hasReplaceableChars(message);

  return (
    <section className="compose-card">
      <div className="compose-card-header">
        <div className="compose-card-title">
          <MessageSquare size={20} />
          <h2>Message</h2>
        </div>
        <span className={`encoding-badge ${isUnicode ? "unicode" : "gsm"}`}>{encoding}</span>
      </div>

      <textarea
        className="message-input"
        rows={6}
        placeholder="Type your message here..."
        value={message}
        onChange={(e) => onChange(e.target.value)}
      />

      <div className="message-meta">
        <span>
          {characters.toLocaleString()} character{characters === 1 ? "" : "s"}
        </span>
        <span>
          {remaining} remaining{segments > 1 ? ` in part ${segments}` : " in this SMS"}
        </span>
        <span className={`message-meta-strong ${segments > MAX_SEGMENTS ? "is-over" : ""}`}>
          {segments} of {MAX_SEGMENTS} SMS parts max
        </span>
      </div>

      {segments > 1 && (
        <p className="message-hint">
          Long messages are sent in parts of {perSegment} characters each and joined on the
          recipient’s phone. Each part is charged as one SMS.
        </p>
      )}

      {isUnicode && (
        <div className="message-warning">
          <AlertTriangle size={18} />
          <div>
            <p>
              This message uses <strong>Unicode</strong>, so each SMS holds 70 characters
              instead of 160. Caused by:
            </p>
            <div className="char-tags">
              {nonGsmChars.slice(0, 12).map((ch) => (
                <span key={ch} className="char-tag">{describeChar(ch)}</span>
              ))}
              {nonGsmChars.length > 12 && (
                <span className="char-tag">+{nonGsmChars.length - 12} more</span>
              )}
            </div>
            {canFix && (
              <button
                className="compose-btn-outline compose-btn-small"
                onClick={() => onChange(replaceSmartChars(message))}
              >
                Replace smart quotes and dashes
              </button>
            )}
          </div>
        </div>
      )}

      <div className="preview-section">
        <p className="compose-label">
          <Smartphone size={16} />
          Preview
        </p>
        <div className="phone-preview">
          <div className={`sms-bubble ${message ? "" : "is-empty"}`}>
            {message || "Your message will appear here."}
          </div>
        </div>
      </div>
    </section>
  );
}