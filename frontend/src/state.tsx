import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError, type AppConfig, type Provider, type Result, type Search } from "./api";

/* ------------------------------------------------------------------ toasts and app-wide data */
interface Toast { id: number; kind: "success" | "error" | "info"; text: string }
export interface Picked { id: string; name: string }
interface Shared {
  config: AppConfig | null; providers: Provider[]; refreshProviders: () => void;
  toasts: Toast[]; notify: (kind: Toast["kind"], text: string) => void; dismiss: (id: number) => void;
  picked: Picked[]; pickedSearch: string | null; togglePick: (item: Picked, searchId?: string | null) => void; clearPicks: () => void;
  latest: string | null; setLatest: (id: string | null) => void;
  activity: number; bumpActivity: () => void;
}
const Context = createContext<Shared | null>(null);
export const useShared = () => {
  const value = useContext(Context);
  if (!value) throw new Error("useShared needs its provider");
  return value;
};
export const MAX_PICKS = 5;

function stored<T>(key: string, fallback: T): T {
  try {
    return (JSON.parse(sessionStorage.getItem(key) ?? "null") as T | null) ?? fallback;
  } catch {
    return fallback;
  }
}
function store(key: string, value: unknown) {
  try { sessionStorage.setItem(key, JSON.stringify(value)); } catch { /* storage can be disabled */ }
}

export function SharedProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [picked, setPicked] = useState<Picked[]>(() => stored("picked", []));
  const [pickedSearch, setPickedSearch] = useState<string | null>(() => stored("pickedSearch", null));
  const [latest, setLatestState] = useState<string | null>(() => stored("latest", null));
  const [activity, setActivity] = useState(0);
  const next = useRef(1);

  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);
  const notify = useCallback((kind: Toast["kind"], text: string) => {
    const id = next.current++;
    setToasts((all) => [...all.slice(-2), { id, kind, text }]);
    window.setTimeout(() => dismiss(id), kind === "error" ? 8000 : 4500);
  }, [dismiss]);
  const refreshProviders = useCallback(() => { api.providers().then(setProviders).catch(() => undefined); }, []);
  useEffect(() => {
    api.config().then(setConfig).catch((e: ApiError) => notify("error", e.message));
    refreshProviders();
  }, [notify, refreshProviders]);
  useEffect(() => store("picked", picked), [picked]);
  useEffect(() => store("pickedSearch", pickedSearch), [pickedSearch]);

  const togglePick = useCallback((item: Picked, searchId?: string | null) => {
    if (picked.some((p) => p.id === item.id)) setPicked(picked.filter((p) => p.id !== item.id));
    else if (picked.length >= MAX_PICKS) notify("info", `You can compare up to ${MAX_PICKS} datasets at a time.`);
    else {
      setPicked([...picked, item]);
      if (searchId) setPickedSearch(searchId);
    }
  }, [picked, notify]);
  const clearPicks = useCallback(() => { setPicked([]); setPickedSearch(null); }, []);
  const setLatest = useCallback((id: string | null) => { setLatestState(id); store("latest", id); }, []);
  const bumpActivity = useCallback(() => setActivity((n) => n + 1), []);

  const value = useMemo(() => ({
    config, providers, refreshProviders, toasts, notify, dismiss, picked, pickedSearch, togglePick, clearPicks, latest, setLatest,
    activity, bumpActivity,
  }), [config, providers, refreshProviders, toasts, notify, dismiss, picked, pickedSearch, togglePick, clearPicks, latest, setLatest,
    activity, bumpActivity]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

/* ------------------------------------------------------------------ data hooks */
export interface Loaded<T> { data: T | null; error: string | null; loading: boolean; reload: () => void }

export function useLoad<T>(load: () => Promise<T>, key: string): Loaded<T> {
  const [state, setState] = useState<{ key: string; data: T | null; error: string | null }>({ key: "", data: null, error: null });
  const [round, setRound] = useState(0);
  const loader = useRef(load);
  loader.current = load;
  useEffect(() => {
    let live = true;
    loader.current().then(
      (data) => live && setState({ key, data, error: null }),
      (error: Error) => live && setState((old) => ({ key, data: old.key === key ? old.data : null, error: error.message })),
    );
    return () => { live = false; };
  }, [key, round]);
  const reload = useCallback(() => setRound((n) => n + 1), []);
  return { data: state.data, error: state.key === key ? state.error : null, loading: state.key !== key, reload };
}

const LIVE = new Set(["queued", "running"]);
export const isLive = (search: Search | null) =>
  !!search && (LIVE.has(search.status) || LIVE.has(search.job?.status ?? ""));

/** Follows a search until it ends, then loads its results. */
export function useSearch(id: string | null) {
  const { bumpActivity, refreshProviders } = useShared();
  const [search, setSearch] = useState<Search | null>(null);
  const [results, setResults] = useState<Result[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [round, setRound] = useState(0);
  useEffect(() => {
    setError(null);
    setMissing(false);
    if (!id) { setSearch(null); setResults(null); return; }
    setSearch((old) => (old?.id === id ? old : null));
    setResults((old) => (search?.id === id ? old : null));
    const abort = new AbortController();
    let timer = 0, wait = 350, sawLive = false;
    const tick = async () => {
      try {
        const next = await api.search(id, abort.signal);
        if (abort.signal.aborted) return;
        setSearch(next);
        setError(null);
        if (isLive(next)) {
          sawLive = true;
          wait = Math.min(1500, wait * 1.15);
          timer = window.setTimeout(tick, wait);
        } else {
          setResults(next.status === "completed" ? await api.results(id) : []);
          if (sawLive) { bumpActivity(); refreshProviders(); }
        }
      } catch (problem) {
        if (abort.signal.aborted) return;
        const failure = problem as ApiError;
        if (failure.status === 404) { setMissing(true); return; }
        setError(failure.message);
        if (failure.status === 0 || failure.status >= 500 || failure.status === 429) timer = window.setTimeout(tick, 4000);
      }
    };
    void tick();
    return () => { abort.abort(); window.clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- restarts only for another search or an explicit reload
  }, [id, round]);
  const reload = useCallback(() => setRound((n) => n + 1), []);
  return { search, results, error, missing, reload };
}

export function useTitle(text: string) {
  useEffect(() => { document.title = text ? `${text} · DataFindr` : "DataFindr"; }, [text]);
}
