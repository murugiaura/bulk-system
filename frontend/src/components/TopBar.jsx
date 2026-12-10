import { Menu, Bell, ChevronDown } from "lucide-react";
import "../styles/TopBar.css";

export default function TopBar({ onMenuClick }) {
  // Placeholder data. We'll replace it with the logged-in user later.
  const user = { name: "Admin User", role: "Administrator", initials: "AU" };
  const unreadCount = 3;

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button className="menu-btn" onClick={onMenuClick} aria-label="Open menu">
          <Menu size={24} />
        </button>
        <span className="system-name">Bulk SMS</span>
      </div>

      <div className="topbar-right">
        <button className="icon-btn" aria-label="Notifications">
          <Bell size={22} />
          {unreadCount > 0 && <span className="badge">{unreadCount}</span>}
        </button>

        <div className="divider" />

        <button className="profile-btn" aria-label="User menu">
          <span className="avatar">{user.initials}</span>
          <span className="profile-text">
            <strong>{user.name}</strong>
            <small>{user.role}</small>
          </span>
          <ChevronDown size={16} className="profile-chevron" />
        </button>
      </div>
    </header>
  );
}