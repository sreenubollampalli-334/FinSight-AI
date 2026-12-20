import { useState } from "react";
import {
  Outlet,
  NavLink,
  Link,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  LayoutDashboard,
  BrainCircuit,
  Building2,
  GitCompare,
  History,
  Bookmark,
  Settings,
  ShieldCheck,
  Plus,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  Moon,
  Sun,
  LogOut,
  ChevronDown,
  ChevronRight,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { useTheme } from "../context/ThemeContext";
import { Brand } from "../pages/Public";
import { Button } from "../components/Common";
import { notify } from "../toast";
const nav = [
  { name: "Dashboard", to: "/dashboard", icon: LayoutDashboard },
  { name: "AI Research", to: "/research", icon: BrainCircuit },
  { name: "Company Explorer", to: "/companies", icon: Building2 },
  { name: "Compare Companies", to: "/compare", icon: GitCompare },
  { name: "Research History", to: "/history", icon: History },
  { name: "Saved Reports", to: "/saved-reports", icon: Bookmark },
  { name: "Settings", to: "/settings", icon: Settings },
];
export function DashboardLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [profile, setProfile] = useState(false);
  const { session, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();
  const links =
    session?.user.role === "ADMIN"
      ? [...nav, { name: "Admin Console", to: "/admin", icon: ShieldCheck }]
      : nav;
  const title =
    links.find((item) => location.pathname.startsWith(item.to))?.name ||
    (location.pathname.startsWith("/reports")
      ? "Research report"
      : "Workspace");
  const initials = session?.user.full_name
    .split(/\s+/)
    .slice(0, 2)
    .map((n) => n[0])
    .join("")
    .toUpperCase();
  const signOut = async () => {
    try {
      await logout();
    } catch {
      notify("Local session cleared. Server sign-out could not be confirmed.");
    } finally {
      navigate("/login", { replace: true });
    }
  };
  return (
    <div
      className={"app-shell " + (collapsed ? "sidebar-collapsed" : "")}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          setDrawer(false);
          setProfile(false);
        }
      }}
    >
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      {drawer && (
        <button
          className="drawer-scrim"
          aria-label="Close navigation"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside
        id="workspace-sidebar"
        className={"sidebar " + (drawer ? "drawer-open" : "")}
      >
        <div className="sidebar-brand">
          <Brand />
          <Button
            variant="ghost"
            className="collapse-button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed((v) => !v)}
          >
            {collapsed ? (
              <PanelLeftOpen size={19} />
            ) : (
              <PanelLeftClose size={19} />
            )}
          </Button>
          <Button
            variant="ghost"
            className="mobile-close"
            aria-label="Close navigation"
            onClick={() => setDrawer(false)}
          >
            <X size={20} />
          </Button>
        </div>
        <Link
          to="/research"
          aria-label="New Research"
          onClick={() => setDrawer(false)}
          className="new-research button primary"
        >
          <Plus size={18} />
          <span>New Research</span>
        </Link>
        <div className="nav-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {links.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              title={item.name}
              aria-label={item.name}
              onClick={() => setDrawer(false)}
              className={({ isActive }) =>
                "nav-link " + (isActive ? "selected" : "")
              }
            >
              <item.icon size={19} />
              <span>{item.name}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <span className="sidebar-footer-dot" />
          <div>
            <strong>FinSight workspace</strong>
            <small>Financial research & analysis</small>
          </div>
        </div>
      </aside>
      <div className="app-body">
        <header className="topbar">
          <div className="topbar-left">
            <Button
              variant="ghost"
              className="mobile-menu"
              aria-label="Open navigation"
              aria-expanded={drawer}
              aria-controls="workspace-sidebar"
              onClick={() => setDrawer((v) => !v)}
            >
              <Menu size={22} />
            </Button>
            <div className="breadcrumbs">
              <Link to="/dashboard">Workspace</Link>
              <ChevronRight size={14} />
              <strong>{title}</strong>
            </div>
          </div>
          <div className="topbar-actions">
            <Button
              variant="ghost"
              aria-label={
                theme === "dark"
                  ? "Switch to light theme"
                  : "Switch to dark theme"
              }
              title="Toggle theme"
              onClick={toggle}
            >
              {theme === "dark" ? <Sun size={19} /> : <Moon size={19} />}
            </Button>
            <div className="profile-wrap">
              <button
                type="button"
                className="profile-button"
                aria-expanded={profile}
                aria-label="User menu"
                onClick={() => setProfile((v) => !v)}
              >
                <span className="avatar">{initials}</span>
                <span className="profile-name">
                  {session?.user.full_name}
                  <small>
                    {session?.user.role === "ADMIN"
                      ? "Administrator"
                      : "Researcher"}
                  </small>
                </span>
                <ChevronDown size={15} />
              </button>
              {profile && (
                <div className="profile-menu">
                  <div className="menu-email">{session?.user.email}</div>
                  <Link to="/settings" onClick={() => setProfile(false)}>
                    <Settings size={16} /> Settings
                  </Link>
                  <button onClick={() => void signOut()}>
                    <LogOut size={16} /> Log out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main id="main-content" className="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
