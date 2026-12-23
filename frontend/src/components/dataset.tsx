import {
  ArrowRight, BadgeCheck, Bookmark, Database, Download, ExternalLink, FileText, Globe2, Layers, LockKeyhole, Plus, Scale,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Collection, type DatasetDetail, type DatasetSummary, type Evaluation, type Explanation, type Duplicate } from "../api";
import { bytes, isOpen, licenseLabel, number, title } from "../format";
import { useShared } from "../state";
import { Artwork } from "./marks";
import { Modal, ScoreRing, State } from "./ui";

export function InspectedBadge({ level }: { level: DatasetSummary["inspection"] }) {
  if (level === "metadata_only") return null;
  const text = level === "full" ? "Inspected: the whole file was read and checked" : "Partly inspected: only part of the file was read";
  return (
    <span className={`verified verified--${level}`} title={text}><BadgeCheck size={23} aria-hidden="true" /><span className="sr-only">{text}</span></span>
  );
}

export function Pills({ dataset }: { dataset: DatasetSummary }) {
  const open = isOpen(dataset.license.category);
  return (
    <ul className="pills" aria-label="Facts">
      <li><Database size={16} aria-hidden="true" />{dataset.rows === null ? "Rows not published" : `${number(dataset.rows)} rows`}</li>
      {dataset.feature_count !== null && <li><Layers size={16} aria-hidden="true" />{number(dataset.feature_count)} features</li>}
      <li><FileText size={16} aria-hidden="true" />{dataset.modalities[0] ? title(dataset.modalities[0]) : "Type not stated"}</li>
      <li className={open ? "pill--open" : ""}>{open ? <Globe2 size={16} aria-hidden="true" /> : <Scale size={16} aria-hidden="true" />}
        {licenseLabel(dataset.license)}</li>
    </ul>
  );
}

export function SaveButton({ dataset, searchId, onChange, labelled }: {
  dataset: DatasetSummary; searchId?: string | null; onChange?: () => void; labelled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(dataset.saved);
  useEffect(() => setSaved(dataset.saved), [dataset.saved]);
  const text = saved ? `Saved. Change collections for ${dataset.name}` : `Save ${dataset.name}`;
  return (
    <>
      <button type="button" className={labelled ? "button button--quiet" : `bookmark ${saved ? "is-saved" : ""}`} onClick={() => setOpen(true)}
        aria-label={text} title={saved ? "Saved" : "Save to a collection"}>
        <Bookmark size={labelled ? 18 : 24} fill={saved ? "currentColor" : "none"} aria-hidden="true" />{labelled && (saved ? "Saved" : "Save")}
      </button>
      {open && <SaveDialog dataset={dataset} searchId={searchId} onClose={() => setOpen(false)}
        onSaved={(value) => { setSaved(value); onChange?.(); }} />}
    </>
  );
}

function SaveDialog({ dataset, searchId, onClose, onSaved }: {
  dataset: DatasetSummary; searchId?: string | null; onClose: () => void; onSaved: (saved: boolean) => void;
}) {
  const { notify } = useShared();
  const [collections, setCollections] = useState<Collection[] | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => api.collections().then((list) => { setCollections(list); return list; });
  useEffect(() => { load().catch((e: Error) => notify("error", e.message)); }, [notify]);
  const holds = (c: Collection) => c.items.some((item) => item.dataset.id === dataset.id);
  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    try { await work(); onSaved((await load()).some(holds)); } catch (e) { notify("error", (e as Error).message); } finally { setBusy(false); }
  };
  const create = (event: FormEvent) => {
    event.preventDefault();
    const wanted = name.trim();
    if (!wanted) return;
    void run(async () => {
      const made = await api.createCollection(wanted);
      await api.saveItem(made.id, dataset.id, { search_id: searchId });
      setName("");
    });
  };
  return (
    <Modal title="Save to a collection" onClose={onClose}>
      <p className="muted">{dataset.name}</p>
      {collections === null ? <State kind="loading" title="Loading your collections" /> : (
        <ul className="choices">
          {collections.map((c) => (
            <li key={c.id}>
              <label><input type="checkbox" checked={holds(c)} disabled={busy} onChange={() => void run(() => holds(c)
                ? api.removeItem(c.id, dataset.id) : api.saveItem(c.id, dataset.id, { search_id: searchId }))} />
                <span>{c.name}</span><small>{c.items.length}</small></label>
            </li>
          ))}
        </ul>
      )}
      <form className="inline-form" onSubmit={create}>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="New collection name" aria-label="New collection name" />
        <button type="submit" className="button button--primary" disabled={busy || !name.trim()}><Plus size={17} aria-hidden="true" />Create and save</button>
      </form>
    </Modal>
  );
}

/** Downloads go straight from the publisher to the browser. DataFindr never re-hosts files. */
export function DownloadDialog({ dataset, onClose }: { dataset: DatasetSummary; onClose: () => void }) {
  const [detail, setDetail] = useState<DatasetDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.dataset(dataset.id).then((v) => setDetail(v.dataset), (e: Error) => setError(e.message)); }, [dataset.id]);
  return (
    <Modal title="Download" onClose={onClose}>
      <p><strong>{dataset.name}</strong><br /><span className="muted">Published by {dataset.publisher ?? "an unnamed publisher"} on {dataset.provider_label}</span></p>
      <p className={isOpen(dataset.license.category) ? "note" : "note note--warn"}>
        {licenseLabel(dataset.license)}. {isOpen(dataset.license.category) ? "Credit the publisher when you reuse the data."
          : "Check the terms on the source page before you use or share the data."}
      </p>
      {error && <State kind="error" title={error} />}
      {!detail && !error && <State kind="loading" title="Looking up the files" />}
      {detail && detail.access === "direct" && detail.files.length > 0 && (
        <ul className="files">
          {detail.files.slice(0, 12).map((file) => (
            <li key={file.url}>
              <span><strong>{file.name}</strong><small>{[file.format?.toUpperCase(), bytes(file.size_bytes)].filter(Boolean).join(", ")}</small></span>
              <a className="button button--primary" href={file.url} target="_blank" rel="noreferrer" download><Download size={17} aria-hidden="true" />Get file</a>
            </li>
          ))}
        </ul>
      )}
      {detail && !(detail.access === "direct" && detail.files.length > 0) && (
        <p className="note"><LockKeyhole size={16} aria-hidden="true" /> {detail.access_note ?? "The publisher offers no direct file link. Get the data on the source page."}</p>
      )}
      <div className="modal__actions">
        <a className="button button--quiet" href={dataset.url} target="_blank" rel="noreferrer"><ExternalLink size={17} aria-hidden="true" />Open source page</a>
      </div>
    </Modal>
  );
}

export function DownloadButton({ dataset }: { dataset: DatasetSummary }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="button button--primary button--download" onClick={() => setOpen(true)} aria-label={`Download ${dataset.name}`}>
        <Download size={20} aria-hidden="true" />Download</button>
      {open && <DownloadDialog dataset={dataset} onClose={() => setOpen(false)} />}
    </>
  );
}

export function PickBox({ dataset, searchId }: { dataset: DatasetSummary; searchId?: string | null }) {
  const { picked, togglePick } = useShared();
  return (
    <label className="pick"><input type="checkbox" checked={picked.some((p) => p.id === dataset.id)}
      onChange={() => togglePick({ id: dataset.id, name: dataset.name }, searchId)} aria-label={`Compare ${dataset.name}`} />Compare</label>
  );
}

export function DatasetCard({ dataset, evaluation, explanation, duplicates, searchId, detailed, onSaved, index }: {
  dataset: DatasetSummary; evaluation?: Evaluation | null; explanation?: Explanation | null; duplicates?: Duplicate[];
  searchId?: string | null; detailed?: boolean; onSaved?: () => void; index?: number;
}) {
  const link = `/dataset/${dataset.id}${searchId ? `?search=${searchId}` : ""}`;
  return (
    <article className={`card ${detailed ? "card--detailed" : ""}`}>
      <Artwork dataset={dataset} index={index} />
      <div className="card__main">
        <h3><Link to={link}>{dataset.name}</Link><InspectedBadge level={dataset.inspection} /></h3>
        <p className="card__text">{dataset.description ?? "The publisher gives no description."}</p>
        <Pills dataset={dataset} />
        {detailed && explanation && <p className="card__why">{explanation.summary}</p>}
        {detailed && (
          <p className="card__source">{dataset.provider_label}{duplicates && duplicates.length > 0
            && <> · also on {duplicates.map((d, i) => <span key={d.url}>{i > 0 && ", "}<a href={d.url} target="_blank" rel="noreferrer" title={d.reason}>{d.label}</a></span>)}</>}</p>
        )}
      </div>
      {evaluation && (
        <div className="card__score">
          <ScoreRing value={evaluation.overall} label="Suitability"
            hint={`Fit for your project, based on ${Math.round(evaluation.evidence * 100)}% of the possible evidence. This is not a data quality score.`} />
          {detailed && (
            <dl className="mini">
              <div><dt>Relevance</dt><dd>{Math.round(evaluation.relevance * 100)}%</dd></div>
              <div><dt>Task fit</dt><dd>{evaluation.task_compatibility === null ? "–" : `${Math.round(evaluation.task_compatibility * 100)}%`}</dd></div>
              <div><dt>Quality</dt><dd>{evaluation.quality === null ? "–" : `${Math.round(evaluation.quality * 100)}%`}</dd></div>
              <div><dt>Evidence</dt><dd>{Math.round(evaluation.evidence * 100)}%</dd></div>
            </dl>
          )}
        </div>
      )}
      <div className="card__actions">
        <DownloadButton dataset={dataset} />
        <Link className="card__details" to={link} aria-label={`View details of ${dataset.name}`}>View Details <ArrowRight size={17} aria-hidden="true" /></Link>
        {detailed && <PickBox dataset={dataset} searchId={searchId} />}
      </div>
      <SaveButton dataset={dataset} searchId={searchId} onChange={onSaved} />
    </article>
  );
}
