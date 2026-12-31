import { useEffect, useState, type ReactNode } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  BarChart3,
  Cpu,
  Factory,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  ScanLine,
  Settings as SettingsIcon,
  X,
} from 'lucide-react';
import { useAuth } from '@/store/auth';
import { useWsStatus } from '@/api/useWebSocket';
import { nowUtcClock, nowUtcDate } from '@/utils/format';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/live', label: 'Live Inspection', icon: ScanLine, end: false },
  { to: '/history', label: 'History', icon: History, end: false },
  { to: '/analytics', label: 'Defect Analytics', icon: BarChart3, end: false },
  { to: '/products', label: 'Products', icon: Package, end: false },
  { to: '/models', label: 'AI Models', icon: Cpu, end: false },
  { to: '/lines', label: 'Production Lines', icon: Factory, end: false },
  { to: '/settings', label: 'Settings', icon: SettingsIcon, end: false },
];

const TITLE_MAP: Record<string, string> = {
  '/': 'Overview',
  '/live': 'Live Inspection',
  '/history': 'Inspection History',
  '/analytics': 'Defect Analytics',
  '/products': 'Product Management',
  '/models': 'AI Model Management',
  '/lines': 'Production Lines',
  '/settings': 'System Settings',
};

const ROLE_STYLE: Record<string, string> = {
  admin: 'bg-accent/15 text-accent border-accent/40',
  operator: 'bg-pass/10 text-pass border-pass/40',
  viewer: 'bg-edge/60 text-dim border-edge',
};

function SidebarContent({ onNavigate }: { onNavigate?: () => void }): JSX.Element {
  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center gap-2.5 px-4 h-14 border-b border-edge shrink-0">
        <div className="relative w-8 h-8 shrink-0" aria-hidden>
          <Factory size={26} className="text-dim" strokeWidth={1.6} />
          <ScanLine size={13} className="absolute -right-0.5 -bottom-0.5 text-accent" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-bold tracking-tight text-ink leading-tight">FactoryVision</div>
          <div className="text-[10px] uppercase tracking-[0.2em] text-accent leading-tight">AI Quality</div>
        </div>
      </div>

      <nav className="flex-1 min-h-0 overflow-y-auto py-3" aria-label="Main navigation">
        <ul className="space-y-0.5 px-2">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors ${
                      isActive
                        ? 'bg-accent/10 text-accent border-l-2 border-accent'
                        : 'text-dim hover:text-ink hover:bg-edge/40 border-l-2 border-transparent'
                    }`
                  }
                >
                  <Icon size={16} strokeWidth={1.8} className="shrink-0" aria-hidden />
                  <span className="truncate">{item.label}</span>
                </NavLink>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="px-4 py-3 border-t border-edge shrink-0 space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] text-mute">FactoryVision AI v1.0</span>
          <span
            className="px-1.5 py-0.5 border border-warn/50 bg-warn/10 text-warn rounded text-[10px] font-bold tracking-wider"
            title="Demo mode: simulated camera, simulated PLC, demo CV engine"
          >
            DEMO
          </span>
        </div>
        <p className="text-[10px] leading-snug text-mute">
          Simulated camera / PLC with the demo CV engine active.
        </p>
      </div>
    </div>
  );
}

export function AppShell(): JSX.Element {
  const { auth, logout } = useAuth();
  const location = useLocation();
  const wsStatus = useWsStatus();
  const [clock, setClock] = useState<string>(nowUtcClock());
  const [date, setDate] = useState<string>(nowUtcDate());
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    const tick = (): void => {
      setClock(nowUtcClock());
      setDate(nowUtcDate());
    };
    tick();
    const t = window.setInterval(tick, 1000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  const title = TITLE_MAP[location.pathname] ?? 'FactoryVision AI';

  return (
    <div className="min-h-screen flex flex-col bg-navy text-ink">
      {/* Sidebar — drawer below lg, fixed on lg */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-60 bg-panel border-r border-edge transition-transform duration-200 lg:translate-x-0 ${
          drawerOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Sidebar"
      >
        <SidebarContent onNavigate={() => setDrawerOpen(false)} />
      </aside>

      {/* Mobile drawer backdrop */}
      {drawerOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setDrawerOpen(false)}
          aria-hidden
        />
      )}

      {/* Main column */}
      <div className="flex-1 flex flex-col min-w-0 lg:pl-60">
        <header className="sticky top-0 z-20 h-14 bg-panel/95 backdrop-blur border-b border-edge flex items-center gap-3 px-4 shrink-0">
          <button
            type="button"
            className="p-1.5 text-dim hover:text-ink lg:hidden transition-colors"
            onClick={() => setDrawerOpen((v) => !v)}
            aria-label={drawerOpen ? 'Close navigation' : 'Open navigation'}
          >
            {drawerOpen ? <X size={18} /> : <Menu size={18} />}
          </button>

          <h1 className="text-sm font-semibold tracking-wide text-ink truncate">{title}</h1>

          <div className="ml-auto flex items-center gap-2 sm:gap-4 min-w-0">
            {/* UTC clock */}
            <div className="hidden md:flex flex-col items-end leading-none">
              <span className="font-mono text-sm text-ink tabular">{clock}</span>
              <span className="text-[10px] text-mute tabular">{date} UTC</span>
            </div>

            {/* WebSocket status */}
            <div
              className="flex items-center gap-1.5 px-2 py-1 border border-edge rounded"
              title={
                wsStatus === 'connected'
                  ? 'WebSocket connected — live event stream active'
                  : wsStatus === 'connecting'
                    ? 'WebSocket connecting…'
                    : 'WebSocket disconnected — retrying'
              }
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  wsStatus === 'connected'
                    ? 'bg-pass dot-pulse'
                    : wsStatus === 'connecting'
                      ? 'bg-warn dot-pulse'
                      : 'bg-fail'
                }`}
                aria-hidden
              />
              <span className="text-[10px] uppercase tracking-wider text-dim hidden sm:inline">
                {wsStatus === 'connected' ? 'Live' : wsStatus === 'connecting' ? 'Linking' : 'Offline'}
              </span>
            </div>

            {/* User chip */}
            {auth !== null && (
              <div className="flex items-center gap-2 min-w-0">
                <div
                  className="hidden sm:flex items-center gap-2 pl-2 border-l border-edge min-w-0"
                  title={`Signed in as ${auth.username}`}
                >
                  <div className="w-7 h-7 rounded-full bg-edge border border-mute/40 flex items-center justify-center text-[11px] font-bold text-accent shrink-0">
                    {auth.username.slice(0, 2).toUpperCase()}
                  </div>
                  <div className="leading-none min-w-0">
                    <div className="text-xs text-ink truncate">{auth.username}</div>
                    <span
                      className={`inline-block mt-0.5 px-1 border rounded text-[9px] font-semibold uppercase tracking-wider ${
                        ROLE_STYLE[auth.role] ?? ROLE_STYLE.viewer
                      }`}
                    >
                      {auth.role}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  className="p-1.5 text-mute hover:text-fail transition-colors"
                  aria-label="Sign out"
                  title="Sign out"
                >
                  <LogOut size={16} />
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 w-full max-w-[1600px] mx-auto px-4 py-5 sm:px-6 min-w-0">
          <Outlet />
        </main>

        <footer className="mt-auto px-4 sm:px-6 py-3 border-t border-edge text-[11px] text-mute flex flex-wrap items-center justify-between gap-2">
          <span>FactoryVision AI — industrial AI quality inspection</span>
          <span className="font-mono">Demo mode: simulated camera / PLC / CV engine</span>
        </footer>
      </div>
    </div>
  );
}

export function PageContainer({ children }: { children: ReactNode }): JSX.Element {
  return <div className="space-y-5">{children}</div>;
}
