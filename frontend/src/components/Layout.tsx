import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BookOpen,
  Building2,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  FolderKanban,
  Gauge,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Search,
  ShieldCheck,
  Upload,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../stores/authStore";

const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { to: "/chat", label: "AI Chat", icon: MessageSquareText },
      { to: "/search", label: "Search Explorer", icon: Search },
      { to: "/conversations", label: "Conversations", icon: History },
    ],
  },
  {
    label: "Knowledge",
    items: [
      { to: "/knowledge-base", label: "Knowledge Graph", icon: BookOpen },
      { to: "/documents", label: "Document Library", icon: FileText },
      { to: "/documents/upload", label: "Upload & Preview", icon: Upload },
      { to: "/collections", label: "Collections", icon: FolderKanban },
      { to: "/ingestion", label: "Ingestion Monitor", icon: Database },
    ],
  },
  {
    label: "Intelligence & Eval",
    items: [
      { to: "/playground", label: "RAG Playground", icon: FlaskConical },
      { to: "/evaluations", label: "Evaluations", icon: Gauge },
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
    ],
  },
  {
    label: "Administration",
    items: [
      { to: "/admin/users", label: "Users & Roles", icon: Users },
      { to: "/admin/organization", label: "Org & MCP", icon: Building2 },
      { to: "/admin/models", label: "Models & Index", icon: Cpu },
      { to: "/admin/monitoring", label: "System Health", icon: Activity },
      { to: "/admin/audit", label: "Audit Logs", icon: ShieldCheck },
    ],
  },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const SidebarContent = (
    <div className="flex flex-col h-full bg-panel border-r border-rule w-60">
      <div className="px-4 py-3.5 border-b border-rule flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded bg-cobalt flex items-center justify-center font-mono text-xs font-bold text-white">
            EK
          </div>
          <div>
            <div className="text-sm font-semibold leading-none text-ink">EKIP Platform</div>
            <div className="text-[11px] text-muted mt-0.5 truncate max-w-[140px]">
              {user?.workspace_name || "Knowledge Base"}
            </div>
          </div>
        </div>
        <button className="lg:hidden text-muted hover:text-ink" onClick={() => setMobileOpen(false)}>
          <X className="w-4 h-4" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-2 mb-1 text-[11px] font-medium text-muted">{group.label}</div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/documents"}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-sm transition-colors ${
                        isActive
                          ? "bg-cobalt/15 text-blue-300 font-medium border border-cobalt/30"
                          : "text-muted hover:text-ink hover:bg-surface border border-transparent"
                      }`
                    }
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-rule">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="text-xs font-medium text-ink truncate">{user?.full_name}</div>
            <div className="text-[11px] text-muted font-mono truncate">{user?.role}</div>
          </div>
          <button
            onClick={handleLogout}
            title="Sign out"
            className="p-1.5 rounded hover:bg-surface text-muted hover:text-crimson transition-colors"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-canvas text-ink">
      {/* Desktop rail */}
      <aside className="hidden lg:block shrink-0 h-screen sticky top-0">{SidebarContent}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="relative z-10 h-full">{SidebarContent}</div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-12 bg-panel border-b border-rule px-4 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button className="lg:hidden text-muted hover:text-ink" onClick={() => setMobileOpen(true)}>
              <Menu className="w-5 h-5" />
            </button>
            <span className="text-xs font-medium text-muted truncate">
              {user?.organization_name}
            </span>
          </div>
          <div className="flex items-center gap-3 text-[11px] font-mono text-muted">
            <span className="hidden sm:inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-surface border border-rule">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald" />
              Qdrant + pgvector
            </span>
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-amber/10 border border-amber/30 text-amber">
              local_extractive
            </span>
          </div>
        </header>

        <main className="flex-1 p-5 lg:p-6 overflow-x-hidden">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
