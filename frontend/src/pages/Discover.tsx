import { Layers } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { api, type Search } from "../api";
import { DatasetCard } from "../components/dataset";
import { GapsPanel, InsightsPanel, InterpretationPanel, Progress, SearchBar, SourceNotice, SourcesPanel } from "../components/search";
import { CardSkeletons, State } from "../components/ui";
import { isLive, useSearch, useShared, useTitle } from "../state";
import { Toolbar, useResultList } from "./resultList";

const SHOWN = 6;

export function Discover() {
  useTitle("");
  const { latest, setLatest, notify } = useShared();
  const { search, results, error, missing, reload } = useSearch(latest);
  const list = useResultList(results);
  const heading = useRef<HTMLHeadingElement>(null);
  const live = isLive(search);
  useEffect(() => { if (missing) setLatest(null); }, [missing, setLatest]);
  const started = (next: Search) => { setLatest(next.id); list.setSort("best"); };
  const act = (work: Promise<unknown>) => void work.then(reload, (e: Error) => notify("error", e.message));
  const relevant = list.shown.filter((r) => r.evaluation.relevance >= 0.35);
  const visible = (relevant.length ? relevant : list.shown).slice(0, SHOWN);
  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <h1 id="hero-title">Find the Right <em>Dataset</em><br />for Your Next Project</h1>
        <p>AI-powered dataset discovery — from your project title to high-quality, ready-to-use datasets.</p>
        <SearchBar onStarted={started} running={live && search ? search.title : null} />
      </section>
      <div className="discover">
        <section className="results" aria-labelledby="results-title">
          <header className="section-head">
            <Layers size={38} strokeWidth={2} className="section-head__icon" aria-hidden="true" />
            <div>
              <h2 id="results-title" ref={heading}>Recommended Datasets</h2>
              <p>{search ? <>{live ? "Searching for" : "Top matches for"} <b>“{search.title}”</b></> : "Your matches appear here"}</p>
            </div>
            {results && results.length > 0 && <Toolbar results={results} list={list} />}
          </header>
          {error && <State kind="error" title={error}><button type="button" className="button button--quiet" onClick={reload}>Try again</button></State>}
          {!latest && !error && (
            <State kind="info" title="Start with a project title">
              Type a title above, upload a document or try a sample. You get ranked datasets with the reasons for every score.
            </State>
          )}
          {search && live && <><Progress search={search} onCancel={() => act(api.cancel(search.id))} /><CardSkeletons /></>}
          {search && <SourceNotice search={search} onRetry={() => act(api.retry(search.id))} />}
          {search?.status === "cancelled" && !live && <State kind="info" title="The search was cancelled"><button type="button" className="button button--quiet" onClick={() => act(api.retry(search.id))}>Start again</button></State>}
          {search?.status === "failed" && !live && <State kind="error" title={search.job?.error ?? "The search could not be finished"}><button type="button" className="button button--quiet" onClick={() => act(api.retry(search.id))}>Try again</button></State>}
          {search?.status === "completed" && results && !live && (
            <>
              {results.length === 0 && <State kind="empty" title="No matching dataset was found">{search.gaps?.headline}</State>}
              {results.length > 0 && visible.length === 0 && <State kind="empty" title="No result fits these filters">Clear a filter to see more.</State>}
              {results.length > 0 && relevant.length === 0 && visible.length > 0 && <p className="notice">{search.gaps?.headline} These are the closest results.</p>}
              {visible.map((r, i) => <DatasetCard key={r.dataset.id} index={i} {...r} searchId={search.id} />)}
              {results.length > 0 && <Link className="see-all" to={`/search/${search.id}`}>See all {results.length} results, scores and research gaps</Link>}
            </>
          )}
        </section>
        <aside className="side" aria-label="Search details">
          <InsightsPanel search={search} />
          <SourcesPanel search={search} />
          {search && !live && <InterpretationPanel search={search} onStarted={started} />}
          {search && !live && <GapsPanel search={search} />}
        </aside>
      </div>
    </>
  );
}
