import { Link } from "react-router-dom";
import { Send, CheckCircle2, XCircle, Wallet, SquarePen } from "lucide-react";
import "../styles/Dashboard.css";

// Placeholder data. We'll replace it with real API data later.
const STATS = [
  { label: "Total Messages Sent", value: "18,500", icon: Send, tone: "blue" },
  { label: "Successful Messages", value: "17,760", icon: CheckCircle2, tone: "green" },
  { label: "Failed Messages", value: "740", icon: XCircle, tone: "red" },
  { label: "Available SMS Balance", value: "12,450", icon: Wallet, tone: "navy" },
];

const RECENT = [
  { id: 1, recipient: "+254 712 345 678", message: "Join us for the town hall meeting this Saturday at 10 AM...", date: "04 Dec 2026, 09:15", status: "Delivered" },
  { id: 2, recipient: "Nakuru Supporters (1,240)", message: "Thank you for your support. Together we move forward...", date: "04 Dec 2026, 08:40", status: "Pending" },
  { id: 3, recipient: "+254 722 987 654", message: "Reminder: voter registration closes this Friday...", date: "03 Dec 2026, 16:05", status: "Failed" },
  { id: 4, recipient: "Youth Group (860)", message: "Youth forum starts at 2 PM. Come with a friend!...", date: "03 Dec 2026, 11:30", status: "Delivered" },
  { id: 5, recipient: "+254 733 456 789", message: "Your feedback matters. Reply with your thoughts...", date: "02 Dec 2026, 14:20", status: "Delivered" },
];

function StatCard({ label, value, icon: Icon, tone }) {
  return (
    <div className="stat-card">
      <div className={"stat-icon " + tone}><Icon size={26} /></div>
      <div>
        <div className="stat-value">{value}</div>
        <div className="stat-label">{label}</div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  return (
    <div className="dashboard">
      <div className="dash-header">
        <div>
          <h1>Dashboard</h1>
          <p>Welcome back! Here's an overview of your messaging activity.</p>
        </div>
        <Link to="/compose" className="compose-btn">
          <SquarePen size={20} />
          Compose Message
        </Link>
      </div>

      <section className="stats-grid">
        {STATS.map((s) => <StatCard key={s.label} {...s} />)}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Recent Messages</h2>
          <Link to="/history" className="view-all">View all</Link>
        </div>

        <div className="table-wrap">
          <table className="msg-table">
            <thead>
              <tr>
                <th>Recipient</th>
                <th>Message</th>
                <th>Date Sent</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {RECENT.map((m) => (
                <tr key={m.id}>
                  <td className="recipient">{m.recipient}</td>
                  <td className="preview">{m.message}</td>
                  <td className="date">{m.date}</td>
                  <td>
                    <span className={"status " + m.status.toLowerCase()}>{m.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}