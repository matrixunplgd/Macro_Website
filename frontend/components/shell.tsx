"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, ReactNode, useContext, useEffect, useState } from "react";
import { api, day } from "@/lib/api";
import { Icon } from "./icons";

export type User = { email: string; name: string; role: string };
const Auth = createContext<{ user: User | null | undefined; refresh: () => void }>({ user: undefined, refresh: () => {} });
export const useAuth = () => useContext(Auth);

const NAV: [string, [string, string][]][] = [
  ["Workspace", [["/", "Dashboard"], ["/currencies", "Currency strength"], ["/central-banks", "Central banks"], ["/calendar", "Economic calendar"], ["/setups", "Opportunities"], ["/alerts", "Tracking & alerts"]]],
  ["Research tools", [["/brief", "Macro brief"], ["/indicators", "Economic indicators"], ["/yields", "Bond yields"], ["/rate-pricing", "Rate pricing"], ["/sentiment", "Market sentiment"], ["/pairs", "Pair analysis"], ["/heatmaps", "Market heatmaps"], ["/scanner", "Forex scanner"], ["/watchlist", "Watchlist"], ["/performance", "Performance"], ["/settings", "Settings"], ["/data-health", "Data health"]]],
];

export default function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [status, setStatus] = useState<{
    demo: boolean;
    scores_day: string | null;
    data_health?: { status: string; sources_ok: number; sources_total: number };
  } | null>(null);
  const [open, setOpen] = useState(false);
  const refresh = () => api("/auth/me").then((r) => setUser(r.user)).catch(() => setUser(null));
  useEffect(() => {
    refresh();
    const loadStatus = () => api("/status").then(setStatus).catch(() => setStatus(null));
    loadStatus();
    const timer = window.setInterval(loadStatus, 60_000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => setOpen(false), [path]);

  return (
    <Auth.Provider value={{ user, refresh }}>
      <div className="layout">
        <aside className={open ? "open" : ""}>
          <Link href="/" className="brand">
            <span className="logo">FX</span>
            <span>FX MACRO<small>INTELLIGENCE</small></span>
          </Link>
          <button className="menu" onClick={() => setOpen(!open)}>Menu</button>
          <nav>
            {NAV.map(([group, links]) => (
              group === "Research tools" ? (
                <details className="nav-tools" key={group}>
                  <summary>{group}</summary>
                  {links.map(([href, label]) => (
                    <Link key={href} href={href} className={path === href || (href !== "/" && path.startsWith(href)) ? "active" : ""}>
                      <Icon name={href} />{label}
                    </Link>
                  ))}
                </details>
              ) : (
                <div key={group}>
                  <p>{group}</p>
                  {links.map(([href, label]) => (
                    <Link key={href} href={href} className={path === href || (href !== "/" && path.startsWith(href)) ? "active" : ""}>
                      <Icon name={href} />{label}
                    </Link>
                  ))}
                </div>
              )
            ))}
          </nav>
        </aside>
        <div className="main">
          <div className="topbar">
            <span className={status?.demo ? "pill warn" : status?.data_health?.status === "healthy" ? "pill good" : "pill warn"}>
              {status?.demo ? "DEMO DATA — fictional figures" : status?.data_health?.status === "healthy" ? `Data checked · ${status.data_health.sources_ok}/${status.data_health.sources_total} sources · scores ${day(status.scores_day)}` : status?.data_health?.status === "waiting" ? "Waiting for first data collection" : `Data attention · scores ${day(status?.scores_day)}`}
            </span>
            <span>
              {user ? (
                <>
                  <span className="muted">{user.name || user.email}</span>{" "}
                  <button className="link" onClick={() => api("/auth/logout", "POST").then(() => location.assign("/"))}>Sign out</button>
                </>
              ) : user === null ? (
                <><Link href="/login">Sign in</Link> · <Link href="/signup">Sign up</Link></>
              ) : null}
            </span>
          </div>
          <main>{children}</main>
          <footer>Fundamental research tool. Not financial advice. No trade execution. Past results do not guarantee future results.</footer>
        </div>
      </div>
    </Auth.Provider>
  );
}

/** Pages that need an account. */
export function Private({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (user === undefined) return <p className="muted">Loading…</p>;
  if (!user)
    return (
      <div className="notice warn">
        This page needs a free account. <Link href="/login">Sign in</Link> or <Link href="/signup">create one</Link>.
      </div>
    );
  return <>{children}</>;
}
