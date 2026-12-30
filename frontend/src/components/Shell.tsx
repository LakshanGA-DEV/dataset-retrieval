import { Bell, Bookmark, Clock3, Compass, Layers, Settings2, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { api, type Job } from "../api";
import { dateTime, plural } from "../format";
import { useShared } from "../state";
import { HomeIcon, Laurel, Logo, Sparkle } from "./marks";
import { Confirm, Popover, Toasts } from "./ui";

const NAV = [
  { to: "/", label: "Discover", Icon: null }, { to: "/explorer", label: "Explorer", Icon: Compass },
  { to: "/collections", label: "Collections", Icon: Bookmark }, { to: "/compare", label: "Compare", Icon: Layers },
  { to: "/history", label: "History", Icon: Clock3 },
];

function NavLinks({ badge }: { badge: number }) {
  return NAV.map(({ to, label, Icon }) => (
    <NavLink key={to} to={to} end={to === "/"} className="nav__link" title={label}>
      {Icon ? <Icon size={24} strokeWidth={1.900} aria-hidden="true" /> : <HomeIcon size={25} />}
      <span>{label}</span>
      {to === "/compare" && badge > 0 && <em className="nav__badge" aria-label={`${badge} selected`}>{badge}</em>}
    </NavLink>
  ));
}

/** The floating panel from the approved design, drawn as a shape so its curved edge scales cleanly. */
function SidebarShape() {
  return (
    <svg className="sidebar__shape" viewBox="0 0 240 840" preserveAspectRatio="xMinYMin meet" aria-hidden="true">
      <defs>
        <linearGradient id="panel" x1="0" y1="0" x2="60" y2="520" gradientUnits="userSpaceOnUse">
          <stop stopColor="#020e1d" /><stop offset=".55" stopColor="#081434" /><stop offset=".8" stopColor="#101a4e" /><stop offset="1" stopColor="#18206a" />
        </linearGradient>
        <linearGradient id="panel-edge" x1="238" y1="0" x2="0" y2="520" gradientUnits="userSpaceOnUse">
          <stop stopColor="#2c4a86" stopOpacity=".05" /><stop offset=".55" stopColor="#3f73c9" stopOpacity=".65" /><stop offset="1" stopColor="#35bfe0" stopOpacity=".7" />
        </linearGradient>
        <linearGradient id="fin" x1="30" y1="480" x2="40" y2="830" gradientUnits="userSpaceOnUse">
          <stop stopColor="#041a2e" /><stop offset=".45" stopColor="#074e66" /><stop offset=".78" stopColor="#0a8ca4" /><stop offset=".95" stopColor="#22e6e2" /><stop offset="1" stopColor="#9afff4" />
        </linearGradient>
        <filter id="fin-glow" x="-60%" y="-20%" width="220%" height="150%"><feGaussianBlur stdDeviation="11" /></filter>
      </defs>
      <path d="M0 832 56 804Q90 786 88 752L48 504Q45 480 70 474L0 500Z" fill="#19e3e6" opacity=".34" filter="url(#fin-glow)" />
      <path d="M0 832 56 804Q90 786 88 752L48 504Q45 482 68 474L0 500Z" fill="url(#fin)" opacity=".92" />
      <path d="M0 832 56 804Q90 786 88 752L48 504" fill="none" stroke="#33dcea" strokeOpacity=".65" />
      <path d="M0 0H238L208 392Q206 424 172 436L66 471Q28 484 0 526Z" fill="url(#panel)" />
      <path d="M238 0 208 392Q206 424 172 436L66 471Q28 484 0 526" fill="none" stroke="url(#panel-edge)" strokeWidth="1.500" />
    </svg>
  );
}

function Notifications() {
  const { activity, notify } = useShared();
  const [data, setData] = useState<{ unseen: number; items: Job[] }>({ unseen: 0, items: [] });
  const load = useCallback(() => { api.notifications().then(setData).catch(() => undefined); }, []);
  useEffect(load, [load, activity]);
  const open = () => {
    if (data.unseen) api.markSeen().then(() => setData((d) => ({ ...d, unseen: 0 }))).catch((e: Error) => notify("error", e.message));
  };
  return (
    <Popover label={data.unseen ? `Notifications, ${data.unseen} new` : "Notifications"} className="round-button" onOpen={open}
      trigger={<><Bell size={25} strokeWidth={2} aria-hidden="true" />{data.unseen > 0 && <i className="dot" />}</>}>
      {(close) => (
        <>
          <h2 className="popover__title">Notifications</h2>
          {data.items.length === 0 && <p className="muted">Finished searches and inspections appear here.</p>}
          <ul className="notices">
            {data.items.map((job) => (
              <li key={job.id} className={job.seen ? "" : "is-new"}>
                <Link to={job.kind === "search" ? `/search/${job.subject_id}` : `/dataset/${job.subject_id}`} onClick={close}>
                  <strong>{job.kind === "search" ? "Search" : "Inspection"} {job.status === "completed" ? "finished" : "failed"}</strong>
                  <span>{job.label}</span>
                  <small>{job.error ?? (job.finished_at ? dateTime(job.finished_at) : "")}</small>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </Popover>
  );
}

function Account() {
  const { config, notify, setLatest, clearPicks, bumpActivity } = useShared();
  const [info, setInfo] = useState<{ searches: number; collections: number; saved: number } | null>(null);
  const [confirm, setConfirm] = useState(false);
  const load = () => { api.workspace().then(setInfo).catch(() => setInfo(null)); };
  return (
    <>
      <Popover label="Your workspace" className="avatar" onOpen={load} trigger={<span className="avatar__orb" />}>
        {(close) => (
          <>
            <h2 className="popover__title">Your workspace</h2>
            <p className="muted">There is no account. This browser holds a private key to your searches and collections.</p>
            {info && <p>{plural(info.searches, "search", "searches")}, {plural(info.collections, "collection")}, {plural(info.saved, "saved dataset")}</p>}
            {config && <p className="muted">Searches are deleted after {config.search_retention_days} days. Uploaded documents are never stored.</p>}
            <a className="popover__link" href="/api/docs" target="_blank" rel="noreferrer"><Settings2 size={16} aria-hidden="true" /> API documentation</a>
            <a className="popover__link" href="/landing.html"><Compass size={16} aria-hidden="true" /> About DataFindr</a>
            <button type="button" className="popover__link popover__link--danger" onClick={() => { close(); setConfirm(true); }}>
              <Trash2 size={16} aria-hidden="true" /> Delete all my data
            </button>
          </>
        )}
      </Popover>
      {confirm && (
        <Confirm title="Delete all your data?" action="Delete everything" onClose={() => setConfirm(false)}
          text="This removes every search and collection made in this browser. It cannot be undone."
          onConfirm={() => api.deleteWorkspace().then(() => {
            setLatest(null); clearPicks(); bumpActivity(); notify("success", "Your data was deleted.");
          }).catch((e: Error) => notify("error", e.message))} />
      )}
    </>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const { config, picked, clearPicks } = useShared();
  const discover = pathname === "/";
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const check = () => setScrolled(window.scrollY > 330);
    check();
    window.addEventListener("scroll", check, { passive: true });
    return () => window.removeEventListener("scroll", check);
  }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return (
    <div className={`shell ${discover ? "shell--discover" : "shell--inner"} ${scrolled ? "is-scrolled" : ""}`}>
      <a className="skip" href="#main">Skip to content</a>
      <div className="cosmos" aria-hidden="true">
        <div className="cosmos__land" /><div className="cosmos__aurora" /><div className="cosmos__stars" /><div className="cosmos__glow" />
      </div>
      <header className="topbar">
        <Link to="/" className="brand" aria-label="DataFindr home">
          <Logo /><span>DataFindr</span><Sparkle size={17} className="brand__spark" />
        </Link>
        <p className="tagline"><Laurel /><span>Dataset Discovery for<br />Researchers &amp; Builders</span><Laurel flip /></p>
        <div className="topbar__tools"><Notifications /><Account /></div>
      </header>
      <aside className="sidebar"><SidebarShape /><nav className="nav" aria-label="Main"><NavLinks badge={picked.length} /></nav></aside>
      {discover && scrolled && <nav className="dock" aria-label="Quick"><NavLinks badge={picked.length} /></nav>}
      <main id="main" tabIndex={-1}>{children}</main>
      <nav className="tabbar" aria-label="Mobile"><NavLinks badge={picked.length} /></nav>
      {picked.length > 0 && pathname !== "/compare" && (
        <div className="tray" role="region" aria-label="Selected for comparison">
          <span>{plural(picked.length, "dataset")} selected</span>
          <button type="button" className="button button--quiet" onClick={clearPicks}>Clear</button>
          {picked.length > 1 ? <Link className="button button--primary" to="/compare">Compare</Link>
            : <span className="muted">Pick one more to compare</span>}
        </div>
      )}
      {config?.demo && <p className="demo-note" role="note">Demonstration data, not live results</p>}
      <Toasts />
    </div>
  );
}
