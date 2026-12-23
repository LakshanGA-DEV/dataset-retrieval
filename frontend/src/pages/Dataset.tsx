import { ArrowLeft, Download, ExternalLink, Microscope, Quote } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, type Column, type DatasetView, type Job, type Profile } from "../api";
import { Bars, Histogram } from "../components/charts";
import { LoadInPython } from "../components/code";
import { DownloadButton, InspectedBadge, PickBox, Pills, SaveButton } from "../components/dataset";
import { Artwork, ProviderMark } from "../components/marks";
import { Choice, Meter, ScoreRing, State } from "../components/ui";
import { bytes, date, dateTime, figure, licenseLabel, number, percent, title, words } from "../format";
import { useLoad, useShared, useTitle } from "../state";

const ACCESS: Record<string, string> = { direct: "Direct download", metadata_only: "Metadata only, files on the source page", auth_required: "Needs an account or accepted terms", restricted: "Restricted", unverified: "Download link not checked" };

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return <dl className="facts facts--wide">{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd className={value ? "" : "is-unknown"}>{value || "Not published"}</dd></div>)}</dl>;
}
function Points({ heading, items, tone }: { heading: string; items: string[]; tone?: string }) {
  if (!items.length) return null;
  return <div className={`points ${tone ? `points--${tone}` : ""}`}><h3>{heading}</h3><ul>{items.map((text) => <li key={text}>{text}</li>)}</ul></div>;
}

function Suitability({ view }: { view: DatasetView }) {
  const e = view.evaluation, x = view.explanation;
  if (!e || !x) {
    return <section className="panel panel--plain"><h2>Suitability</h2><p className="muted">Scores depend on a project. Open this dataset from a search to see how well it fits.</p></section>;
  }
  return (
    <section className="panel panel--plain" id="suitability"><h2>Suitability for “{view.search?.title}”</h2>
      <p className="lead">{x.summary}</p>
      <div className="score-row">
        <ScoreRing value={e.overall} label="Suitability" size={104} /><ScoreRing value={e.relevance} label="Relevance" size={78} tone="violet" />
        <ScoreRing value={e.task_compatibility} label="Task fit" size={78} tone="violet" /><ScoreRing value={e.quality} label="Data quality" size={78} tone="violet" />
        <ScoreRing value={e.evidence} label="Evidence" size={78} tone="violet" />
      </div>
      <p className="muted">Suitability describes the fit with your project according to the evidence. It does not predict how accurate a model will be. Scoring version {e.version}.</p>
      <div className="columns"><Points heading="Strengths" items={x.strengths} tone="good" /><Points heading="Weaknesses" items={x.weaknesses} tone="warn" /><Points heading="Check first" items={x.limitations} /></div>
      <details className="breakdown"><summary>How each score was calculated</summary>
        <div className="table-wrap"><table><thead><tr><th>Dimension</th><th>Weight</th><th>Score</th><th>Why</th></tr></thead><tbody>
          {e.dimensions.map((d) => <tr key={d.key}><th scope="row">{d.label}</th><td>{percent(d.weight)}</td><td><Meter value={d.score} />{d.score === null ? "Not scored" : percent(d.score)}</td>
            <td>{[...d.reasons, ...d.assumptions].join(" ")}{d.missing.length > 0 && <span className="muted"> Missing: {d.missing.join(" ")}</span>}</td></tr>)}
        </tbody></table></div>
        <p className="muted">Dimensions without evidence are left out and the other weights are scaled up. They are never counted as zero.</p>
      </details>
      <div className="columns">
        {x.models.length > 0 && <Points heading="Models worth testing" items={x.models.map((m) => `${m.model}: ${m.why}`)} />}
        <Points heading="Use cases" items={x.use_cases} />
      </div>
    </section>
  );
}

function ColumnCard({ column, rows }: { column: Column; rows: number }) {
  const stats = column.stats;
  return (
    <article className="column"><header><h4>{column.name}</h4><span className="tag">{words(column.type)}</span></header>
      <p className="muted">{column.missing ? `${number(column.missing)} missing (${percent(column.missing_share, 1)})` : "No missing values"}, {number(column.unique)} unique{column.outliers ? `, ${number(column.outliers)} outliers (IQR rule)` : ""}</p>
      {column.histogram.length > 0 ? <Histogram data={column.histogram} name={column.name} />
        : column.top_values.length > 0 ? <Bars unit="Rows" total={rows} data={column.top_values.slice(0, 5).map((v) => ({ label: String(v.value), value: v.count }))} /> : null}
      {stats?.mean !== undefined && <p className="column__stats">mean {figure(stats.mean)}, median {figure(stats.median)}, sd {figure(stats.std)}</p>}
      {column.issues.length > 0 && <p className="column__issues">{column.issues.map(words).join(", ")}</p>}
    </article>
  );
}

function Quality({ profile, provider, preprocessing }: { profile: Profile; provider: number | null; preprocessing: { step: string; why: string }[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? profile.columns : profile.columns.slice(0, 9);
  const differs = provider !== null && profile.verified_rows !== null && provider !== profile.verified_rows;
  return (
    <>
      <section className="panel panel--plain"><h2>Inspection</h2>
        <p>{profile.level === "full" ? "The whole file was read." : "Only part of the data was read, so totals are not final."} {profile.file_name}{profile.member && `, ${profile.member}`}, {bytes(profile.file_bytes)}, {dateTime(profile.inspected_at)}.</p>
        {profile.warnings.map((w) => <p className="note note--warn" key={w}>{w}</p>)}
        {differs && <p className="note note--warn">The source states {number(provider)} records, but the file has {number(profile.verified_rows!)}.</p>}
        <dl className="totals totals--four"><div><dt>{profile.format === "images" ? "Pictures" : profile.verified_rows === null ? "Rows read" : "Rows, verified"}</dt><dd>{number(profile.rows)}</dd></div><div><dt>Columns</dt><dd>{number(profile.column_count)}</dd></div>
          <div><dt>Missing cells</dt><dd>{percent(profile.missing_cells / Math.max(1, profile.rows * profile.column_count), 1)}</dd></div><div><dt>Duplicate rows</dt><dd>{number(profile.duplicate_rows)}</dd></div></dl>
        {profile.balance && <div className="balance"><h3>Class balance of “{profile.balance.column}”</h3><Bars unit="Rows" total={profile.rows} data={profile.balance.classes.map((c) => ({ label: String(c.value), value: c.count }))} />
          <p className="muted">The largest class has {profile.balance.ratio.toFixed(1)} times as many rows as the smallest.</p></div>}
        {profile.columns.some((c) => c.missing) && <div className="balance"><h3>Missing values by column</h3><Bars unit="Missing" total={profile.rows} tone="violet" data={profile.columns.filter((c) => c.missing).sort((a, b) => b.missing - a.missing).slice(0, 10).map((c) => ({ label: c.name, value: c.missing }))} /></div>}
        <p className="fingerprint">SHA-256 <code>{profile.sha256}</code></p>
      </section>
      <section className="panel panel--plain"><h2>Preview</h2>
        {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrolling region must be reachable by keyboard */}
        <div className="table-wrap preview" tabIndex={0} role="region" aria-label="Sample rows"><table><thead><tr>{profile.preview.columns.map((c, i) => <th key={`${c}${i}`} scope="col">{c}</th>)}</tr></thead>
          <tbody>{profile.preview.rows.map((row, r) => <tr key={r}>{row.map((cell, c) => <td key={c} className={cell === null ? "is-unknown" : typeof cell === "number" ? "is-number" : ""}>{cell === null ? "missing" : String(cell)}</td>)}</tr>)}</tbody></table></div>
        <p className="muted">First {profile.preview.rows.length} rows of the file.</p></section>
      <section className="panel panel--plain"><h2>Columns</h2><div className="column-grid">{shown.map((c, i) => <ColumnCard key={`${c.name}${i}`} column={c} rows={profile.rows} />)}</div>
        {profile.columns.length > 9 && <button type="button" className="button button--quiet" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${profile.columns.length} columns`}</button>}</section>
      {preprocessing.length > 0 && <section className="panel panel--plain"><h2>Suggested preparation</h2><ol className="steps">{preprocessing.map((s) => <li key={s.step}><strong>{s.step}</strong> {s.why}</li>)}</ol><p className="muted">These are suggestions. DataFindr never changes the data.</p></section>}
    </>
  );
}

function InspectPanel({ view, onDone }: { view: DatasetView; onDone: () => void }) {
  const { notify, bumpActivity } = useShared();
  const [job, setJob] = useState<Job | null>(view.job);
  const live = job?.status === "queued" || job?.status === "running";
  useEffect(() => {
    if (!live || !job) return;
    const timer = window.setInterval(() => {
      api.job(job.id).then((next) => {
        setJob({ ...job, ...next });
        if (next.status === "completed") { notify("success", "The inspection is finished."); onDone(); bumpActivity(); }
        if (next.status === "failed") bumpActivity();
      }).catch(() => undefined);
    }, 700);
    return () => window.clearInterval(timer);
  }, [live, job, notify, onDone, bumpActivity]);
  const [file, setFile] = useState("");
  const start = () => { api.inspect(view.dataset.id, file || undefined).then(setJob, (e: Error) => notify("error", e.message)); };
  const can = view.dataset.access === "direct" || view.dataset.access === "unverified";
  return (
    <section className="panel panel--insights inspect"><h2><Microscope size={25} aria-hidden="true" />{view.profile ? "Inspected file" : "Not inspected yet"}</h2>
      {!view.profile && <p>Everything shown so far comes from the source's description. An inspection reads the real file and checks its rows, gaps and duplicates.</p>}
      {live && <div className="progress__bar" role="progressbar" aria-label={job?.stage ?? "Inspection"} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((job?.progress ?? 0) * 100)}><span style={{ width: `${Math.max(4, (job?.progress ?? 0) * 100)}%` }} /></div>}
      {live && <p role="status">{job?.stage}</p>}
      {job?.status === "failed" && <p className="note note--warn" role="alert">{job.error}</p>}
      {can && view.inspectable.length > 1 && <Choice label="File" value={file} onChange={setFile}
        options={[["", "Choose the best file for me"], ...view.inspectable.map((f): [string, string] => [f.url, f.size_bytes ? `${f.name} (${bytes(f.size_bytes)})` : f.name])]} />}
      {can ? <button type="button" className="button button--primary" onClick={start} disabled={live}>{view.profile ? "Inspect again" : "Inspect the file"}</button>
        : <p className="note">{view.dataset.access_note ?? "The source offers no file that can be read automatically."}</p>}
    </section>
  );
}

export default function Dataset() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const searchId = params.get("search");
  const { data: view, error, reload } = useLoad(() => api.dataset(id, searchId), `${id}|${searchId}`);
  useTitle(view?.dataset.name ?? "Dataset");
  if (error) return <div className="page"><State kind="error" title={error}><button type="button" className="button button--quiet" onClick={reload}>Try again</button></State></div>;
  if (!view) return <div className="page"><State kind="loading" title="Loading the dataset" /></div>;
  const d = view.dataset;
  const link = (url: string | null, text?: string) => (url && /^https?:/.test(url) ? <a href={url} target="_blank" rel="noreferrer">{text ?? url}</a> : url);
  return (
    <div className="page page--dataset">
      {view.search && <Link className="back" to={`/search/${view.search.id}`}><ArrowLeft size={17} aria-hidden="true" />Back to “{view.search.title}”</Link>}
      <header className="dataset-head"><Artwork dataset={d} />
        <div><h1>{d.name}<InspectedBadge level={d.inspection} /></h1><p className="dataset-head__source"><ProviderMark id={d.provider} size={24} />{d.provider_label}{d.publisher && `, ${d.publisher}`}</p><Pills dataset={d} /></div>
        <div className="dataset-head__actions"><DownloadButton dataset={d} /><a className="button button--quiet" href={d.url} target="_blank" rel="noreferrer"><ExternalLink size={17} aria-hidden="true" />Source page</a>
          <SaveButton dataset={d} searchId={searchId} labelled onChange={reload} /><PickBox dataset={d} searchId={searchId} /></div></header>
      <div className="split">
        <div>
          <Suitability view={view} />
          {view.profile && <Quality profile={view.profile} provider={d.provider_rows} preprocessing={view.explanation?.preprocessing ?? []} />}
          <LoadInPython examples={view.loading_code} />
          <section className="panel panel--plain"><h2>About this dataset</h2><p className="prose">{d.description ?? "The publisher gives no description."}</p>{d.tags.length > 0 && <p className="queries">{d.tags.slice(0, 14).map((t) => <code key={t}>{t}</code>)}</p>}</section>
          {!view.profile && d.features.length > 0 && <section className="panel panel--plain"><h2>Columns listed by the source</h2><div className="table-wrap"><table><thead><tr><th>Name</th><th>Role</th><th>Type</th><th>Description</th></tr></thead>
            <tbody>{d.features.slice(0, 60).map((f) => <tr key={f.name}><th scope="row">{f.name}</th><td>{f.role}</td><td>{f.type ?? ""}</td><td>{f.description ?? ""}</td></tr>)}</tbody></table></div></section>}
        </div>
        <aside className="side" aria-label="Dataset facts">
          <InspectPanel key={view.job?.id ?? "none"} view={view} onDone={reload} />
          <section className="panel panel--plain"><h2>Licence and access</h2><Facts rows={[["Licence", link(d.license.url, licenseLabel(d.license)) ?? licenseLabel(d.license)], ["Access", ACCESS[d.access]], ["Files", d.files.length ? `${number(d.files.length)}, ${d.formats.map((f) => f.toUpperCase()).join(", ") || "format not stated"}` : null], ["Size", d.size_bytes ? bytes(d.size_bytes) : null]]} />
            <p className="muted">The licence belongs to the publisher. DataFindr links to the data and does not re-host it.</p></section>
          <section className="panel panel--plain"><h2>Metadata</h2><Facts rows={[["Tasks", d.tasks.map(title).join(", ")], ["Target", d.target], ["Domain", d.domain], ["Place", d.geography], ["Period", d.time_coverage], ["Published", d.published_at && date(d.published_at)], ["Updated", d.updated_at && date(d.updated_at)]]} /></section>
          <section className="panel panel--plain"><h2>Provenance</h2><Facts rows={[["Source", link(d.url, d.provider_label)], ["Source ID", <code key="id">{d.external_id}</code>], ["DOI", d.doi && link(`https://doi.org/${d.doi}`, d.doi)], ["Documentation", link(d.documentation_url, "Open")], ["Citation", d.citation && <span className="citation">{d.citation}</span>], ["Metadata fetched", dateTime(d.last_fetched_at)]]} />
            {view.duplicates.length > 0 && <><h3>Also published at</h3><ul className="plain">{view.duplicates.map((x) => <li key={x.url}><a href={x.url} target="_blank" rel="noreferrer">{x.label}: {x.name}</a> <span className="muted">({x.reason})</span></li>)}</ul></>}
            <a className="button button--quiet button--small" href={`/api/datasets/${d.id}/report`} download><Download size={15} aria-hidden="true" />Export summary</a> <a className="button button--quiet button--small" href={`/api/datasets/${d.id}/report?format=bib`} download><Quote size={15} aria-hidden="true" />Cite (BibTeX)</a></section>
        </aside>
      </div>
    </div>
  );
}
