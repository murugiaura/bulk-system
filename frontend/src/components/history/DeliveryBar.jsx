// Green = delivered, blue = accepted but not confirmed yet, red = failed.
// Whatever is left over (still queued) stays grey.
export default function DeliveryBar({ counts, total, showText = true }) {
  const pct = (n) => (total ? (n / total) * 100 : 0);
  return (
    <div className="delivery">
      <div
        className="delivery-bar"
        role="img"
        aria-label={`${counts.delivered} delivered, ${counts.failed} failed out of ${total}`}
      >
        <span className="seg delivered" style={{ width: `${pct(counts.delivered)}%` }} />
        <span className="seg submitted" style={{ width: `${pct(counts.submitted)}%` }} />
        <span className="seg failed" style={{ width: `${pct(counts.failed)}%` }} />
      </div>
      {showText && (
        <span className="delivery-text">
          {counts.delivered.toLocaleString()} delivered · {counts.failed.toLocaleString()} failed
        </span>
      )}
    </div>
  );
}