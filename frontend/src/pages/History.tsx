import { ArrowRight, Search as SearchIcon, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type HistoryItem } from "../api";
import { Confirm, ScoreRing, State } from "../components/ui";
import { dateTime, plural } from "../format";
import { useLoad, useShared, useTitle } from "../state";

export default function History() {
  useTitle("History");
  const { notify, latest, setLatest, activity } = useShared();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [removing, setRemoving] = useState<HistoryItem | null>(null);
  const { data, error, reload } = useLoad(() => api.history(query, page), `${query}|${page}|${activity}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / 20)) : 1;
  return (
    <div className="page">
      <header className="page__head"><div><h1>History</h1><p>Your earlier searches in this browser.</p></div>
        <label className="searchbox"><SearchIcon size={19} aria-hidden="true" /><input type="search" value={query} onChange={(e) => { setQuery(e.target.value); setPage(1); }} placeholder="Search by title" aria-label="Search your history" /></label></header>
      {error && <State kind="error" title={error}><button type="button" className="button button--quiet" onClick={reload}>Try again</button></State>}
      {!data && !error && <State kind="loading" title="Loading your searches" />}
      {data?.total === 0 && <State kind="empty" title={query ? "No search has this title" : "No searches yet"}>{!query && <Link to="/">Start your first search</Link>}</State>}
      <ol className="history">
        {data?.items.map((item) => (
          <li key={item.id}>
            <ScoreRing value={item.top_score} size={56} tone="violet" hint="Suitability of the best result" />
            <div><h2><Link to={`/search/${item.id}`}>{item.title}</Link></h2>
              <p className="muted">{dateTime(item.created_at)}{item.domain && ` · ${item.domain}`}{item.parent_id && " · refined"}{item.demo && " · demonstration data"}</p>
              {item.status === "completed"
                ? <p>{plural(item.relevant ?? 0, "relevant match", "relevant matches")}, {item.sources_ok} of {item.sources_total} sources answered.{item.top.length > 0 && <> Best: {item.top.join(", ")}.</>}</p>
                : <p>Status: {item.status}</p>}</div>
            <Link className="button button--quiet" to={`/search/${item.id}`}>Open<ArrowRight size={16} aria-hidden="true" /></Link>
            <button type="button" className="icon-button" onClick={() => setRemoving(item)} aria-label={`Delete the search ${item.title}`}><Trash2 size={18} /></button>
          </li>
        ))}
      </ol>
      {pages > 1 && <nav className="pager" aria-label="Pages"><button type="button" className="button button--quiet" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page} of {pages}</span><button type="button" className="button button--quiet" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button></nav>}
      {removing && <Confirm title="Delete this search?" text={`“${removing.title}” and its scores are removed. Saved datasets stay in your collections.`} action="Delete search" onClose={() => setRemoving(null)}
        onConfirm={() => api.removeSearch(removing.id).then(() => { if (latest === removing.id) setLatest(null); reload(); }, (e: Error) => notify("error", e.message))} />}
    </div>
  );
}
