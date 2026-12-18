import { formatCalendarDay } from "../../utils/history";
import { INTERVALS, niceAxis } from "../../utils/charts";

// the axis has 4 gaps, so 5 lines: 0, 1/4, 2/4, 3/4 and the top
const compact = new Intl.NumberFormat([], { notation: "compact", maximumFractionDigits: 1 });

// Rounds the highest value up to a "round" axis maximum, so the axis reads
// 0, 200, 400, 600, 800 instead of 0, 140, 280, 420, 560.


export default function ActivityChart({ activity }) {
  const total = activity.reduce((sum, a) => sum + a.recipients, 0);

  if (total === 0) {
    return <div className="dash-chart-empty">No messages sent in this period.</div>;
  }

  const busiest = activity.reduce((best, a) => (a.recipients > best.recipients ? a : best));
  const { step, top } = niceAxis(busiest.recipients);
  const ticks = Array.from({ length: INTERVALS + 1 }, (_, i) => step * (INTERVALS - i)); // top to 0
  const labelEvery = activity.length > 14 ? 5 : 1; // keeps the day numbers from crowding
  const count = activity.length;

  return (
    <>
      <div className="dash-chart-summary">
        <span>
          Total: <strong>{total.toLocaleString()}</strong>
        </span>
        <span>
          Busiest day: <strong>{formatCalendarDay(busiest.date)}</strong> (
          {busiest.recipients.toLocaleString()})
        </span>
      </div>

      <div className="dash-chart2" style={{ "--cols": count }}>
        {/* Value axis */}
        <div className="dash-y-axis" aria-hidden="true">
          {ticks.map((tick, i) => (
            <span key={tick} className="dash-y-label" style={{ top: `${(i / INTERVALS) * 100}%` }}>
              {compact.format(tick)}
            </span>
          ))}
        </div>

        {/* Gridlines and bars */}
        <div className="dash-plot">
          <div className="dash-grid" aria-hidden="true">
            {ticks.map((tick, i) => (
              <i key={tick} style={{ top: `${(i / INTERVALS) * 100}%` }} />
            ))}
          </div>

          <div className="dash-bars" role="list" aria-label="Recipients messaged each day">
            {activity.map((a, index) => {
              const height = (a.recipients / top) * 100;
              const side = index < count * 0.2 ? "tip-left" : index > count * 0.8 ? "tip-right" : "";
              const label = `${formatCalendarDay(a.date)}: ${a.recipients.toLocaleString()} recipients in ${a.messages} message${a.messages === 1 ? "" : "s"}`;
              return (
                <div
                  key={a.date}
                  role="listitem"
                  tabIndex={0}
                  aria-label={label}
                  className={`dash-col ${index === count - 1 ? "is-today" : ""}`}
                  style={{ "--h": `${height}%` }}
                >
                  <div className="dash-bar2" style={{ minHeight: a.recipients > 0 ? 2 : 0 }} />
                  <div className={`dash-tip ${side}`} aria-hidden="true">
                    <strong>{formatCalendarDay(a.date)}</strong>
                    <span>{a.recipients.toLocaleString()} recipients</span>
                    <span>
                      {a.messages} message{a.messages === 1 ? "" : "s"}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Day numbers */}
        <div className="dash-x-axis" aria-hidden="true">
          {activity.map((a, index) => (
            <span key={a.date}>{index % labelEvery === 0 ? Number(a.date.slice(8)) : ""}</span>
          ))}
        </div>
      </div>
    </>
  );
}