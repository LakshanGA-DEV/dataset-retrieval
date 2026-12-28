import { Download } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Search } from "../api";
import { DatasetCard } from "../components/dataset";
import { GapsPanel, InsightsPanel, InterpretationPanel, Progress, SourceNotice, SourcesPanel } from "../components/search";
import { PrioritiesButton } from "../components/priorities";
import { CardSkeletons, Popover, State } from "../components/ui";
import { dateTime } from "../format";
import { isLive, useSearch, useShared, useTitle } from "../state";
import { FilterFields, Toolbar, useResultList } from "./resultList";

export default function Results() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { notify, setLatest } = useShared();
  const { search, results, error, missing, reload } = useSearch(id);
  const list = useResultList(results);
  useTitle(search?.title ?? "Results");
  const live = isLive(search);
  const started = (next: Search) => { setLatest(next.id); navigate(`/search/${next.id}`); };
  const act = (work: Promise<unknown>) => void work.then(reload, (e: Error) => notify("error", e.message));
  if (missing) return <div className="page"><State page kind="empty" title="This search does not exist">It may have been deleted, or it belongs to another browser.</State></div>;
  if (!search) return <div className="page">{error ? <State page kind="error" title={error} /> : <State kind="loading" title="Loading the search" />}</div>;
  return (
    <div className="page">
      <header className="page__head">
        <div><h1>{search.title}</h1>
          <p>{dateTime(search.created_at)}{search.parent_id && ", refined search"}{search.scoring_version && `, scoring ${search.scoring_version}`}</p></div>
        {results && results.length > 0 && (
          <Popover label="Export this search" className="pill-button" trigger={<><Download size={18} aria-hidden="true" />Export</>}>
            {(close) => <ul className="menu">{[["md", "Report (Markdown)"], ["csv", "Table (CSV)"], ["json", "Full data (JSON)"]].map(([key, text]) => (
              <li key={key}><a href={`/api/searches/${id}/report?format=${key}`} download onClick={close}>{text}</a></li>))}</ul>}
          </Popover>
        )}
      </header>
      <div className="split">
        <div>
          {search.queries.length > 0 && <p className="queries"><span>Searched for</span>{search.queries.map((q) => <code key={q.text}>{q.text}</code>)}</p>}
          {live && <><Progress search={search} onCancel={() => act(api.cancel(search.id))} /><CardSkeletons count={4} /></>}
          <SourceNotice search={search} onRetry={() => act(api.retry(search.id))} />
          {!live && results && results.length === 0 && <State kind="empty" title={search.status === "completed" ? "No matching dataset was found" : `The search was ${search.status}`}>
            <p>{search.gaps?.headline ?? search.job?.error}</p><button type="button" className="button button--quiet" onClick={() => act(api.retry(search.id))}>Try again</button></State>}
          {!live && results && results.length > 0 && (
            <>
              <div className="list-head"><p role="status">{list.shown.length} of {results.length} results</p><div className="list-head__tools"><PrioritiesButton search={search} onChanged={() => { list.setSort("best"); reload(); }} /><Toolbar results={results} list={list} /></div></div>
              {list.shown.length === 0 && <State kind="empty" title="No result fits these filters">Clear a filter to see more.</State>}
              {list.shown.map((r, i) => <DatasetCard key={r.dataset.id} index={i} {...r} searchId={search.id} detailed />)}
            </>
          )}
        </div>
        <aside className="side" aria-label="Search details">
          <InterpretationPanel search={search} onStarted={started} />
          {results && results.length > 0 && <section className="panel panel--plain side__filters"><h2>Filters</h2><FilterFields results={results} list={list} /></section>}
          {!live && <GapsPanel search={search} full />}
          <InsightsPanel search={search} />
          <SourcesPanel search={search} />
        </aside>
      </div>
    </div>
  );
}
