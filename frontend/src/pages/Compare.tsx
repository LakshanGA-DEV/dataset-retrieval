import { Download, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type Combination } from "../api";
import { ScoreGroups } from "../components/charts";
import { InspectedBadge } from "../components/dataset";
import { Artwork } from "../components/marks";
import { State } from "../components/ui";
import { useLoad, useShared, useTitle } from "../state";

const VERDICT: Record<string, [string, string]> = {
  join_possible: ["A join looks possible", "good"], append_possible: ["Rows might be stacked", "good"], unlikely: ["Unlikely to combine well", "warn"],
  not_supported: ["No basis for combining", "bad"], unknown: ["Not enough information", "idle"],
};

const SCORE_ROWS = new Set(["Overall suitability", "Project relevance", "Task compatibility", "Data quality (inspected)", "Evidence level", "Main limitation"]);

function Pair({ pair }: { pair: Combination }) {
  const [text, tone] = VERDICT[pair.verdict] ?? [pair.verdict, "idle"];
  return (
    <article className="pair"><h3>{pair.left} <span aria-label="and">+</span> {pair.right}</h3>
      <p className={`verdict verdict--${tone}`}>{text}</p>
      <p className="muted">Based on {pair.basis}. {Math.round(pair.column_similarity * 100)}% of column names agree. Combined licence: {pair.license}.</p>
      <ul>{[...pair.notes, ...pair.problems].map((line) => <li key={line}>{line}</li>)}</ul>
      {pair.shared_columns.length > 0 && <p className="queries"><span>Shared columns</span>{pair.shared_columns.slice(0, 10).map((c) => <code key={c}>{c}</code>)}</p>}
    </article>
  );
}

export default function Compare() {
  useTitle("Compare");
  const { picked, pickedSearch, togglePick, clearPicks, notify } = useShared();
  const ids = picked.map((p) => p.id);
  const ready = ids.length >= 2;
  const { data, error, loading } = useLoad(() => (ready ? api.compare(ids, pickedSearch) : Promise.resolve(null)), `${ids.join()}|${pickedSearch}`);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const url = URL.createObjectURL(await api.compareReport(ids, pickedSearch));
      const link = Object.assign(document.createElement("a"), { href: url, download: "datafindr-comparison.md" });
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) { notify("error", (e as Error).message); } finally { setBusy(false); }
  };
  const scored = data?.datasets.some((d) => d.evaluation);
  return (
    <div className="page">
      <header className="page__head"><div><h1>Compare</h1><p>{data?.search ? <>Scored for “{data.search.title}”</> : "Put datasets side by side before you commit to one."}</p></div>
        {ready && <span className="head-tools"><button type="button" className="button button--quiet" onClick={clearPicks}>Clear</button>
          <button type="button" className="button button--primary" disabled={busy} onClick={() => void save()}><Download size={18} aria-hidden="true" />Export</button></span>}</header>
      {!ready && <State kind="empty" title={picked.length ? "Pick one more dataset" : "Nothing selected yet"}>
        Tick “Compare” on two to five datasets in your <Link to="/history">results</Link>, <Link to="/collections">collections</Link> or the <Link to="/explorer">Explorer</Link>.</State>}
      {error && <State kind="error" title={error} />}
      {ready && loading && !data && <State kind="loading" title="Comparing" />}
      {data && ready && (
        <>
          <div className="table-wrap compare-table"><table>
            <thead><tr><td />{data.datasets.map(({ dataset: d }) => (
              <th scope="col" key={d.id}><Artwork dataset={d} /><Link to={`/dataset/${d.id}${data.search ? `?search=${data.search.id}` : ""}`}>{d.name}</Link><InspectedBadge level={d.inspection} />
                <small>{d.provider_label}</small><button type="button" className="icon-button" aria-label={`Remove ${d.name}`} onClick={() => togglePick({ id: d.id, name: d.name })}><X size={16} /></button></th>))}</tr></thead>
            <tbody>{data.rows.map((row) => <tr key={row.label}><th scope="row">{row.label}</th>{row.values.map((v, i) => <td key={data.datasets[i]?.dataset.id} className={v === null ? "is-unknown" : ""}>{v ?? (SCORE_ROWS.has(row.label) ? "Not known" : "Not published")}</td>)}</tr>)}</tbody>
          </table></div>
          {scored && <section className="panel panel--plain panel--chart"><h2>Scores</h2>
            <ScoreGroups metrics={["Suitability", "Relevance", "Task fit", "Quality", "Evidence"]} series={data.datasets.map(({ dataset: d, evaluation: e }) => ({
              name: d.name, values: [e?.overall ?? null, e?.relevance ?? null, e?.task_compatibility ?? null, e?.quality ?? null, e?.evidence ?? null] }))} />
            <p className="muted">A question mark means the value is not known. Quality needs a file inspection.</p></section>}
          <section className="pairs"><h2>Can they be combined?</h2><p className="muted">Matching column names are only a hint. Check definitions, units and overlap before you merge anything.</p>
            <div className="pairs__grid">{data.combinations.map((p) => <Pair key={`${p.left}${p.right}`} pair={p} />)}</div></section>
        </>
      )}
    </div>
  );
}
