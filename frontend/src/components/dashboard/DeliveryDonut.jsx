const RADIUS = 40;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

function formatPercent(value, total) {
  if (value === 0) return "0%";
  const pct = (value / total) * 100;
  return pct < 1 ? "<1%" : `${Math.round(pct)}%`;
}

export default function DeliveryDonut({ messages }) {
  const total = messages.recipients;

  if (total === 0) {
    return <p className="dash-empty">Nothing to show until you send a message.</p>;
  }

  const parts = [
    { key: "delivered", label: "Delivered", value: messages.delivered },
    { key: "submitted", label: "Accepted, awaiting confirmation", value: messages.submitted },
    { key: "failed", label: "Failed", value: messages.failed },
    { key: "queued", label: "Not sent yet", value: messages.queued },
  ];
  const rate = Math.round((messages.delivered / total) * 100);

  // Each arc is a dashed circle: a dash as long as its share, then a gap for the rest.
  // The offset moves the start of each arc to where the previous one ended.
  let used = 0;
  const arcs = parts
    .filter((p) => p.value > 0)
    .map((p) => {
      const length = (p.value / total) * CIRCUMFERENCE;
      const arc = { ...p, length, offset: -used };
      used += length;
      return arc;
    });

  const summary = parts.map((p) => `${p.value} ${p.label.toLowerCase()}`).join(", ");

  return (
    <div className="dash-donut-wrap">
      <div className="dash-donut">
        <svg viewBox="0 0 100 100" role="img" aria-label={`${rate}% delivered. ${summary}.`}>
          <circle cx="50" cy="50" r={RADIUS} fill="none" stroke="#e2e8f0" strokeWidth="14" />
          {arcs.map((arc) => (
            <circle
              key={arc.key}
              className={`dash-arc ${arc.key}`}
              cx="50"
              cy="50"
              r={RADIUS}
              fill="none"
              strokeWidth="14"
              strokeDasharray={`${arc.length} ${CIRCUMFERENCE - arc.length}`}
              strokeDashoffset={arc.offset}
              transform="rotate(-90 50 50)"
            />
          ))}
        </svg>
        <div className="dash-donut-center">
          <strong>{rate}%</strong>
          <span>delivered</span>
        </div>
      </div>

      <ul className="dash-legend">
        {parts.map((p) => (
          <li key={p.key}>
            <span className={`dash-dot ${p.key}`} />
            <span className="dash-legend-label">{p.label}</span>
            <strong>{p.value.toLocaleString()}</strong>
            <span className="dash-legend-pct">{formatPercent(p.value, total)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}