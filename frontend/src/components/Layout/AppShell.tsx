import React, { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Bell,
  Bot,
  Code2,
  Cpu,
  FolderGit2,
  FolderKanban,
  GitBranch,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  Search,
  Settings,
  TerminalSquare,
  UserCircle2,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useWorkspaceRefs } from "../../context/WorkspaceContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/projects", label: "My Projects", icon: FolderKanban },
  { to: "/projects/new", label: "New Project", icon: PlusCircle },
  { to: "/workspace", label: "AI Workspace", icon: TerminalSquare },
  { to: "/agents", label: "AI Agents", icon: Bot },
  { to: "/providers", label: "Model Providers", icon: Cpu },
  { to: "/editor", label: "Code Editor", icon: Code2 },
  { to: "/executions", label: "Execution History", icon: History },
  { to: "/git", label: "Git History", icon: GitBranch },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth();
  const {
    projects,
    selectedProjectId,
    setSelectedProjectId,
    models,
    selectedModelId,
    setSelectedModelId,
    globalSearch,
    setGlobalSearch,
  } = useWorkspaceRefs();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navigate = useNavigate();

  const handleProjectChange = (projectId: string) => {
    setSelectedProjectId(projectId);
  };

  return (
    <div className="df-shell">
      {/* Left Sidebar */}
      <aside
        className={`df-sidebar p-3 ${mobileMenuOpen ? "d-flex position-fixed top-0 start-0 h-100 z-3" : "d-none d-lg-flex"}`}
        aria-label="Primary Navigation"
      >
        <div className="d-flex align-items-center justify-content-between mb-4 px-2">
          <div className="d-flex align-items-center gap-2">
            <div
              className="rounded-3 d-flex align-items-center justify-content-center"
              style={{
                width: 34,
                height: 34,
                background: "linear-gradient(135deg, #6366f1, #06b6d4)",
              }}
            >
              <FolderGit2 size={18} color="#fff" />
            </div>
            <div>
              <div className="fw-bold lh-1 text-white">DevForge AI</div>
              <small className="text-secondary" style={{ fontSize: "0.7rem" }}>
                Phase 1 Platform
              </small>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm btn-outline-secondary d-lg-none"
            onClick={() => setMobileMenuOpen(false)}
          >
            ✕
          </button>
        </div>

        <nav className="d-flex flex-column gap-1 flex-grow-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/" || to === "/projects"}
              className={({ isActive }) => `df-nav-link ${isActive ? "active" : ""}`}
              onClick={() => setMobileMenuOpen(false)}
            >
              <Icon size={16} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="pt-3 border-top border-secondary-subtle">
          <div className="px-2 py-2 rounded-3 bg-dark border border-secondary-subtle">
            <div className="d-flex align-items-center justify-content-between">
              <small className="text-secondary">Execution Mode</small>
              <span className="badge df-badge-phase">Foundation</span>
            </div>
            <div className="small text-light mt-1">Zero-trust Sandbox Ready</div>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-grow-1 d-flex flex-column min-w-0">
        {/* Top Navigation */}
        <header className="df-topbar px-3 px-lg-4 d-flex align-items-center justify-content-between gap-2">
          <div className="d-flex align-items-center gap-2">
            <button
              type="button"
              className="btn btn-sm btn-outline-secondary d-lg-none"
              aria-label="Toggle Menu"
              onClick={() => setMobileMenuOpen((v) => !v)}
            >
              <Menu size={18} />
            </button>

            <select
              aria-label="Project selector"
              className="form-select form-select-sm bg-dark border-secondary-subtle text-light"
              style={{ maxWidth: 210 }}
              value={selectedProjectId}
              onChange={(e) => handleProjectChange(e.target.value)}
            >
              {projects.length === 0 ? (
                <option value="">No projects yet</option>
              ) : (
                projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))
              )}
            </select>

            <div className="input-group input-group-sm d-none d-md-flex" style={{ width: 240 }}>
              <span className="input-group-text bg-dark border-secondary-subtle text-secondary">
                <Search size={14} />
              </span>
              <input
                type="search"
                className="form-control bg-dark border-secondary-subtle text-light"
                placeholder="Search projects..."
                value={globalSearch}
                onChange={(e) => {
                  setGlobalSearch(e.target.value);
                  navigate("/projects");
                }}
              />
            </div>
          </div>

          <div className="d-flex align-items-center gap-2">
            <select
              aria-label="AI model selector"
              className="form-select form-select-sm bg-dark border-secondary-subtle text-light d-none d-sm-block"
              style={{ maxWidth: 210 }}
              value={selectedModelId}
              onChange={(e) => setSelectedModelId(e.target.value)}
            >
              {models.length === 0 ? (
                <option value="">No AI model configured</option>
              ) : (
                models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.display_name} ({m.is_local ? "Local" : "Cloud"})
                  </option>
                ))
              )}
            </select>

            <button
              type="button"
              className="btn btn-sm btn-outline-secondary position-relative"
              title="Notifications"
              onClick={() => navigate("/providers")}
            >
              <Bell size={15} />
              {models.length === 0 && (
                <span
                  className="position-absolute top-0 start-100 translate-middle p-1 bg-warning border border-dark rounded-circle"
                  title="No AI model configured"
                />
              )}
            </button>

            <div className="dropdown">
              <button
                type="button"
                className="btn btn-sm btn-outline-secondary d-flex align-items-center gap-2"
                onClick={() => navigate("/settings")}
              >
                <UserCircle2 size={16} />
                <span className="d-none d-md-inline">{user?.username}</span>
              </button>
            </div>

            <button
              type="button"
              className="btn btn-sm btn-outline-danger"
              title="Logout"
              onClick={() => void logout()}
            >
              <LogOut size={15} />
            </button>
          </div>
        </header>

        <main className="p-3 p-lg-4 flex-grow-1">{children}</main>
      </div>
    </div>
  );
};

