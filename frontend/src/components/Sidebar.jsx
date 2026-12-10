import { NavLink } from "react-router-dom";
import {
  LayoutDashboard, SquarePen, Users, History, Settings,
  MessageSquareText, ChevronsLeft, ChevronsRight, X,
} from "lucide-react";
import "../styles/Sidebar.css";

const MENU = [
  { label: "Dashboard", path: "/", icon: LayoutDashboard },
  { label: "Compose Message", path: "/compose", icon: SquarePen },
  { label: "Contacts", path: "/contacts", icon: Users },
  { label: "Message History", path: "/history", icon: History },
  { label: "Settings", path: "/settings", icon: Settings },
];

function NavItem({ item, collapsed, onNavigate }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.path}
      end={item.path === "/"}
      onClick={onNavigate}
      className={({ isActive }) => "nav-item" + (isActive ? " active" : "")}
      title={collapsed ? item.label : undefined}
    >
      <Icon size={22} className="nav-icon" />
      <span className="nav-label">{item.label}</span>
    </NavLink>
  );
}

export default function Sidebar({ collapsed, onToggle, mobileOpen, onCloseMobile }) {
  return (
    <>
      {mobileOpen && <div className="sidebar-backdrop" onClick={onCloseMobile} />}

      <aside
        className={
          "sidebar" + (collapsed ? " collapsed" : "") + (mobileOpen ? " mobile-open" : "")
        }
      >
        <div className="sidebar-brand">
          <div className="brand-logo"><MessageSquareText size={28} /></div>
          <div className="brand-text">
            <h1>Bulk SMS</h1>
            <p>Message Management</p>
          </div>
          <button className="mobile-close" onClick={onCloseMobile} aria-label="Close menu">
            <X size={22} />
          </button>
        </div>

        <nav className="sidebar-nav">
          {MENU.map((item) => (
            <NavItem key={item.path} item={item} collapsed={collapsed} onNavigate={onCloseMobile} />
          ))}
        </nav>

        <button className="collapse-btn" onClick={onToggle} aria-label="Toggle sidebar">
          {collapsed ? <ChevronsRight size={20} /> : <ChevronsLeft size={20} />}
          <span className="nav-label">Collapse</span>
        </button>

        <svg className="sidebar-swoosh" viewBox="0 0 280 90" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 90 C 90 70, 170 20, 280 0 L280 90 Z" fill="#1fa463" opacity="0.9" />
          <path d="M0 90 C 100 80, 190 40, 280 22 L280 90 Z" fill="#ffffff" opacity="0.9" />
          <path d="M0 90 C 110 88, 200 62, 280 48 L280 90 Z" fill="#0f3558" />
        </svg>
      </aside>
    </>
  );
}