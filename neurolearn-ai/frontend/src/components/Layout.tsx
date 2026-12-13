import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity, BarChart3, BookOpen, Bot, BrainCircuit, ChevronsLeft, Download, FileText, Home,
  LayoutDashboard, LogOut, Menu, Moon, Search, Settings, Sparkles, Sun, TrendingUp, UploadCloud, UserRound, X,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useInstallPrompt } from "../lib/pwa";
import { useTheme } from "../lib/theme";
import { useToast } from "../lib/toast";
import { Logo, LogoMark } from "./Logo";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/acquisition", label: "Knowledge Acquisition", icon: UploadCloud },
  { to: "/knowledge", label: "Knowledge Base", icon: BookOpen },
  { to: "/nlp", label: "NLP Analysis", icon: Sparkles },
  { to: "/ml", label: "Machine Learning", icon: BrainCircuit },
  { to: "/predictive", label: "Predictive Analytics", icon: TrendingUp },
  { to: "/activity", label: "Learning Activity", icon: Activity },
  { to: "/reports", label: "Reports", icon: FileText },
  { to: "/settings", label: "Settings", icon: Settings },
];

/** Phone bottom bar (V 6 style); every other section stays in the menu drawer. */
const BOTTOM_NAV = [
  { to: "/", label: "Home", icon: Home },
  { to: "/knowledge", label: "Knowledge", icon: BookOpen },
  { to: "/assistant", label: "Assistant", icon: Bot },
  { to: "/predictive", label: "Analytics", icon: TrendingUp },
  { to: "/settings", label: "Profile", icon: UserRound },
];

const initials = (name?: string) => (name ?? "").split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();

function SidebarContent({ collapsed, onNavigate, onCollapse, onExpand, onClose }:
  { collapsed: boolean; onNavigate?: () => void; onCollapse?: () => void; onExpand?: () => void; onClose?: () => void }) {
  const { user } = useAuth();
  return (
    <div className="flex h-full flex-col">
      <div className={clsx("flex items-center gap-2 px-2 pb-4 pt-1", collapsed && "flex-col")}>
        {collapsed && onExpand ? (
          <button onClick={onExpand} aria-label="Expand sidebar" title="Expand sidebar" className="rounded-xl transition hover:scale-105">
            <Logo collapsed />
          </button>
        ) : <Logo collapsed={collapsed} />}
        {/* The collapse arrow shows only while expanded; a collapsed panel opens again when you click its logo or any tab. */}
        {onCollapse && !collapsed && (
          <button onClick={onCollapse} aria-label="Collapse sidebar" title="Collapse sidebar"
                  className="ml-auto grid h-9 w-9 shrink-0 place-items-center rounded-full text-slate-700 transition hover:bg-white/70 dark:text-navy-100 dark:hover:bg-white/10">
            <ChevronsLeft className="h-5 w-5" />
          </button>
        )}
        {onClose && <button className="icon-btn ml-auto !h-9 !w-9" onClick={onClose} aria-label="Close menu"><X className="h-4 w-4" /></button>}
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto" aria-label="Main navigation">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/"} title={collapsed ? label : undefined}
                   onClick={() => { if (collapsed) onExpand?.(); onNavigate?.(); }}
                   className={({ isActive }) => clsx(
                     "group relative flex items-center gap-3.5 rounded-2xl px-3.5 py-2.5 text-[14px] font-medium transition",
                     collapsed && "justify-center px-0",
                     isActive ? "text-slate-900 dark:text-white" : "text-slate-700 hover:bg-white/50 dark:text-navy-200 dark:hover:bg-white/[.08]",
                   )}>
            {({ isActive }) => (
              <>
                {isActive && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-2xl bg-white/90 shadow-soft dark:bg-white/[.14] dark:shadow-none"
                                          transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                <Icon className={clsx("relative h-5 w-5 shrink-0", isActive ? "text-brand-600 dark:text-brand-400" : "text-slate-600 dark:text-navy-300")} />
                {!collapsed && <span className="relative truncate">{label}</span>}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      {!collapsed && user && (
        <div className="mt-3 rounded-[18px] bg-gradient-to-br from-white/80 to-slate-100/80 p-3.5 dark:from-white/[.06] dark:to-brand-500/20">
          <p className="text-[13px] font-semibold">How Learnix learns</p>
          <p className="muted mt-1 text-[11px] leading-relaxed">
            New knowledge is indexed instantly and used by the assistant. ML models change only when you explicitly retrain them.
          </p>
        </div>
      )}
    </div>
  );
}

export function Layout() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("nl-sidebar") === "1");
  const [mobileOpen, setMobileOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const { user, logout } = useAuth();
  const { available, install } = useInstallPrompt();
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [menu, setMenu] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  const [scrolled, setScrolled] = useState(false);
  useEffect(() => { setMenu(false); setSearchOpen(false); }, [location.pathname]);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const toggleCollapse = () => {
    localStorage.setItem("nl-sidebar", collapsed ? "0" : "1");
    setCollapsed(!collapsed);
  };
  const search = (e: FormEvent) => {
    e.preventDefault();
    if (q.trim()) navigate(`/knowledge?semantic=${encodeURIComponent(q.trim())}`);
  };
  const doInstall = async () => {
    if (await install()) toast.success("Learnix AI installed", "Launch it from your home screen, desktop or start menu.");
  };

  const searchForm = (
    <form onSubmit={search} className="relative w-full">
      <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500 dark:text-navy-400" />
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Semantic search across knowledge..."
             className="input !rounded-full !py-2.5 pl-10 shadow-soft dark:shadow-none" aria-label="Search knowledge" />
    </form>
  );

  return (
    <div className="flex min-h-[100dvh] gap-3.5 p-0 lg:p-3.5">
      {/* Desktop sidebar: floating glass panel */}
      <aside className={clsx("glass sticky top-3.5 hidden h-[calc(100dvh-28px)] shrink-0 overflow-y-auto rounded-glass px-3.5 py-[18px] transition-[width] duration-300 lg:block",
                             collapsed ? "w-[84px]" : "w-[262px]")}>
        <SidebarContent collapsed={collapsed} onCollapse={toggleCollapse} onExpand={toggleCollapse} />
      </aside>

      {/* Phone / tablet drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.div className="fixed inset-0 z-40 bg-slate-900/40 dark:bg-black/60 lg:hidden" initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMobileOpen(false)} />
            <motion.aside className="fixed bottom-2.5 left-2.5 top-2.5 z-50 w-[262px] overflow-y-auto rounded-glass border border-white/80 bg-[#FBF8EE]/[.97] px-3.5 py-[18px] shadow-card dark:border-white/10 dark:bg-[#0A0A0A]/[.97] lg:hidden"
                          style={{ paddingTop: "calc(18px + env(safe-area-inset-top, 0px))" }}
                          initial={{ x: -300 }} animate={{ x: 0 }} exit={{ x: -300 }} transition={{ type: "spring", damping: 30, stiffness: 300 }}>
              <SidebarContent collapsed={false} onNavigate={() => setMobileOpen(false)} onClose={() => setMobileOpen(false)} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className={clsx("sticky top-0 z-20 flex min-h-[46px] items-center gap-2.5 px-3.5 pb-2.5 pt-[calc(12px+env(safe-area-inset-top,0px))] transition-[background-color,box-shadow] duration-200 lg:-mt-3.5 lg:rounded-b-[22px] lg:px-3 lg:pb-3 lg:pt-3.5",
          // Stays pinned on phone and web; turns solid as soon as the page scrolls.
          scrolled ? "bg-[#F5EED9] shadow-[0_6px_18px_rgba(120,90,10,.12)] dark:bg-black dark:shadow-[0_1px_0_rgba(255,255,255,.08)]" : "bg-transparent")}>
          <button className="icon-btn lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          {/* Phone: centred logo (V 6) */}
          <div className="pointer-events-none absolute left-1/2 flex -translate-x-1/2 items-center gap-2 lg:hidden">
            <LogoMark size={32} />
            <span className="text-[20px] font-extrabold tracking-wide">LEARNIX</span>
          </div>
          <div className="hidden w-full max-w-md lg:block">{searchForm}</div>
          <div className="ml-auto flex items-center gap-2.5">
            <button className="icon-btn lg:hidden" onClick={() => setSearchOpen(!searchOpen)} aria-label="Search knowledge" aria-expanded={searchOpen}>
              <Search className="h-5 w-5" />
            </button>
            {available && (
              <button className="btn-primary hidden !py-2 sm:inline-flex" onClick={() => void doInstall()}><Download className="h-4 w-4" /> Install app</button>
            )}
            <button className="icon-btn hidden sm:grid" onClick={toggle} aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}>
              {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
            </button>
            <div className="relative">
              <button onClick={() => setMenu(!menu)} aria-haspopup="menu" aria-expanded={menu} aria-label="Account menu"
                      className="grid h-[42px] w-[42px] place-items-center rounded-full bg-gradient-to-br from-[#F7DE97] to-[#F4D775] text-sm font-bold text-ink shadow-[0_4px_14px_rgba(195,166,75,.3)] transition active:scale-90">
                {initials(user?.full_name)}
              </button>
              <AnimatePresence>
                {menu && (
                  <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
                              className="card absolute right-0 z-30 mt-2 w-60 p-2" role="menu" onMouseLeave={() => setMenu(false)}>
                    <div className="px-3 py-2">
                      <p className="truncate text-sm font-semibold">{user?.full_name}</p>
                      <p className="muted truncate text-xs">{user?.email} · <span className="capitalize">{user?.role}</span></p>
                    </div>
                    <button role="menuitem" className="btn-ghost w-full !justify-start !rounded-2xl" onClick={() => { setMenu(false); navigate("/settings"); }}>
                      <Settings className="h-4 w-4" /> Settings</button>
                    <button role="menuitem" className="btn-ghost w-full !justify-start !rounded-2xl" onClick={() => { setMenu(false); navigate("/reports"); }}>
                      <BarChart3 className="h-4 w-4" /> Reports</button>
                    <button role="menuitem" className="btn-ghost w-full !justify-start !rounded-2xl sm:hidden" onClick={() => { setMenu(false); toggle(); }}>
                      {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />} {theme === "dark" ? "Light mode" : "Dark mode"}</button>
                    {available && (
                      <button role="menuitem" className="btn-ghost w-full !justify-start !rounded-2xl sm:hidden" onClick={() => { setMenu(false); void doInstall(); }}>
                        <Download className="h-4 w-4" /> Install app</button>
                    )}
                    <button role="menuitem" className="btn-ghost w-full !justify-start !rounded-2xl text-rose-500" onClick={async () => { await logout(); navigate("/login"); }}>
                      <LogOut className="h-4 w-4" /> Sign out</button>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </header>
        {searchOpen && <div className={clsx("sticky top-[calc(66px+env(safe-area-inset-top,0px))] z-10 px-3.5 pb-2 lg:hidden", scrolled && "bg-[#F5EED9] dark:bg-black")}>{searchForm}</div>}

        <main className="mx-auto w-full max-w-[1500px] px-3.5 pb-[calc(68px+env(safe-area-inset-bottom,0px))] pt-2 lg:px-0 lg:pb-4 lg:pt-1">
          <AnimatePresence mode="wait">
            <motion.div key={location.pathname} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      {/* Phone bottom navigation (V 6) */}
      <nav className="fixed inset-x-0 bottom-0 z-30 flex justify-around rounded-t-[20px] border-t border-white/80 bg-[#FBF8EE] px-1.5 pt-1 shadow-[0_-8px_24px_rgba(120,90,10,.12)] dark:border-white/10 dark:bg-[#0C0C0C] dark:shadow-[0_-1px_0_rgba(255,255,255,.06)] lg:hidden"
           style={{ paddingBottom: "calc(4px + env(safe-area-inset-bottom, 0px))" }} aria-label="Quick navigation">
        {BOTTOM_NAV.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/"}
                   className={({ isActive }) => clsx("relative flex min-w-[56px] flex-col items-center gap-px rounded-[14px] px-2.5 py-1 text-[10.5px] font-semibold leading-tight transition",
                     isActive ? "text-slate-900 dark:text-white" : "text-slate-700 dark:text-navy-300")}>
            {({ isActive }) => (
              <>
                {isActive && <motion.span layoutId="bottom-active" className="absolute inset-0 rounded-[14px] bg-white shadow-soft dark:bg-white/[.14] dark:shadow-none"
                                          transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
                <Icon className="relative h-5 w-5 text-brand-600 dark:text-brand-400" />
                <span className="relative">{label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
