import { FileCheck2, Search as SearchIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { Bars } from "../components/charts";
import { DatasetCard, PickBox } from "../components/dataset";
import { CardSkeletons, Choice, State } from "../components/ui";
import { number, title } from "../format";
import { useLoad, useShared, useTitle } from "../state";

export default function Explorer() {
  useTitle("Explorer");
  const { providers } = useShared();
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  const query = Object.fromEntries(params);
  const page = Number(query.page ?? 1);
  const { data, error, loading, reload } = useLoad(() => api.explore({ size: "20", ...query }), params.toString());
  const set = (key: string, value: string) => setParams((old) => {
    const next = new URLSearchParams(old);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "page") next.delete("page");
    return next;
  }, { replace: key !== "page" });
  useEffect(() => {
    if (text === (params.get("q") ?? "")) return;
    const timer = window.setTimeout(() => set("q", text.trim()), 300);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only typing should trigger the delayed search
  }, [text]);
  const name = (id: string) => providers.find((p) => p.id === id)?.label ?? id;
  const facet = (values: Record<string, number> | undefined, all: string, label = title): [string, string][] =>
    [["", all], ...Object.entries(values ?? {}).filter(([k]) => k !== "not_stated").sort((a, b) => b[1] - a[1]).map(([k, n]): [string, string] => [k, `${label(k)} (${n})`])];
  const pages = data ? Math.max(1, Math.ceil(data.total / data.size)) : 1;
  const chart = (values: Record<string, number>, label = title) =>
    Object.entries(values).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, value]) => ({ label: label(k), value }));
  return (
    <div className="page">
      <header className="page__head"><div><h1>Explorer</h1><p>Every dataset that searches on this server have discovered so far.</p></div>
        <Link className="button button--quiet" to="/check"><FileCheck2 size={18} aria-hidden="true" />Check your own file</Link></header>
      <div className="split">
        <div>
          <div className="explorer-bar">
            <label className="searchbox"><SearchIcon size={19} aria-hidden="true" /><input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Search names, descriptions and tags" aria-label="Search discovered datasets" /></label>
            <Choice label="Source" value={query.provider ?? ""} onChange={(v) => set("provider", v)} options={facet(data?.facets.provider, "All sources", name)} />
            <Choice label="Data type" value={query.modality ?? ""} onChange={(v) => set("modality", v)} options={facet(data?.facets.modality, "All data types")} />
            <Choice label="Licence" value={query.license ?? ""} onChange={(v) => set("license", v)} options={facet(data?.facets.license, "All licences")} />
            <Choice label="Sort" value={query.sort ?? "recent"} onChange={(v) => set("sort", v === "recent" ? "" : v)} options={[["recent", "Recently found"], ["name", "Name"], ["rows", "Most records"]]} />
            <label className="check"><input type="checkbox" checked={query.inspected === "true"} onChange={(e) => set("inspected", e.target.checked ? "true" : "")} />Inspected only</label>
          </div>
          {error && <State kind="error" title={error}><button type="button" className="button button--quiet" onClick={reload}>Try again</button></State>}
          {loading && !data && <CardSkeletons count={5} />}
          {data && <p className="muted" role="status">{number(data.total)} datasets</p>}
          {data && data.total === 0 && <State kind="empty" title={data.facets.total ? "Nothing fits this search" : "Nothing discovered yet"}>
            {data.facets.total ? "Use fewer words or clear a filter." : "Run a search on Discover. Every dataset it finds is added here."}</State>}
          {data?.items.map((d, i) => <div className="explorer-row" key={d.id}><DatasetCard dataset={d} index={i} /><PickBox dataset={d} /></div>)}
          {pages > 1 && (
            <nav className="pager" aria-label="Pages">
              <button type="button" className="button button--quiet" disabled={page <= 1} onClick={() => set("page", String(page - 1))}>Previous</button>
              <span>Page {page} of {pages}</span>
              <button type="button" className="button button--quiet" disabled={page >= pages} onClick={() => set("page", String(page + 1))}>Next</button>
            </nav>
          )}
        </div>
        {data && data.facets.total > 0 && (
          <aside className="side" aria-label="Index overview">
            <section className="panel panel--insights"><h2>Index overview</h2>
              <dl className="totals"><div><dt>Datasets</dt><dd>{number(data.facets.total)}</dd></div><div><dt>Inspected</dt><dd>{number(data.facets.inspected)}</dd></div></dl></section>
            <section className="panel panel--plain"><h2>By source</h2><Bars unit="Datasets" data={chart(data.facets.provider, name)} /></section>
            <section className="panel panel--plain"><h2>By data type</h2><Bars unit="Datasets" tone="violet" data={chart(data.facets.modality)} /></section>
          </aside>
        )}
      </div>
    </div>
  );
}
