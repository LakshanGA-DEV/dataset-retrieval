import {
  BarChart3, Boxes, CircleAlert, CloudUpload, Copy, FileText, Heart, House, Layers, Leaf, LoaderCircle, MessageSquareText, PackageCheck,
  Search as SearchIcon, ShieldCheck, SlidersHorizontal, Target, X,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Attribute, type ProviderRun, type Refinement, type Search } from "../api";
import { number, plural, title, words } from "../format";
import { isLive, useShared } from "../state";
import { ProviderMark, Sparkle } from "./marks";
import { Choice, Modal } from "./ui";

const SAMPLES = [
  { text: "House Price Prediction", Icon: House, tone: "cyan" }, { text: "Crop Yield Analysis", Icon: Leaf, tone: "green" },
  { text: "Disease Detection", Icon: Heart, tone: "pink" }, { text: "Sentiment Analysis", Icon: MessageSquareText, tone: "blue" },
];

/** `running` is the title of a search that has not finished. Another title can be searched at any time. */
export function SearchBar({ onStarted, running }: { onStarted: (search: Search) => void; running: string | null }) {
  const { config, notify, providers } = useShared();
  const [text, setText] = useState("");
  const [skipped, setSkipped] = useState<string[]>([]);
  const [description, setDescription] = useState("");
  const [showDetails, setShowDetails] = useState(false);
  const [sending, setSending] = useState(false);
  const [reading, setReading] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const file = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    // "/" jumps to the title, as on many search pages. Typing in a field is never interrupted.
    const jump = (event: KeyboardEvent) => {
      const at = event.target as HTMLElement;
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || at.closest?.("input, textarea, select, dialog")) return;
      event.preventDefault();
      input.current?.focus();
    };
    document.addEventListener("keydown", jump);
    return () => document.removeEventListener("keydown", jump);
  }, []);
  const usable = providers.filter((p) => p.state !== "needs_configuration" && p.state !== "not_implemented");
  const asked = usable.filter((p) => !skipped.includes(p.id));
  const start = async (wanted: string, about = description, only = asked.length < usable.length ? asked.map((p) => p.id) : undefined) => {
    const clean = wanted.trim();
    if (clean.length < 3 || !/\p{L}/u.test(clean)) {
      setProblem("Enter a project title with at least one word.");
      input.current?.focus();
      return;
    }
    if (clean === running && !about.trim() && !only) return; // the same search is already on its way
    if (only && !only.length) { setProblem("Choose at least one source."); return; }
    setProblem(null);
    setSending(true);
    try {
      onStarted(await api.createSearch({ title: clean, description: about.trim() || undefined, providers: only }));
      setWarnings([]);
    } catch (error) { setProblem((error as Error).message); } finally { setSending(false); }
  };
  const read = async (chosen: File | undefined) => {
    if (!chosen) return;
    if (config && chosen.size > config.max_upload_bytes) {
      setProblem(`The file is larger than ${Math.round(config.max_upload_bytes / 1048576)} MB.`);
      return;
    }
    setProblem(null);
    setReading(true);
    try {
      const found = await api.upload(chosen);
      if (found.title) setText(found.title);
      if (found.description) { setDescription(found.description); setShowDetails(true); }
      setWarnings(found.warnings);
      notify("success", found.title ? "Title found. Check it, then search." : "The document was read, but no title was found.");
      input.current?.focus();
    } catch (error) { setProblem((error as Error).message); } finally {
      setReading(false);
      if (file.current) file.current.value = "";
    }
  };
  const submit = (event: FormEvent) => { event.preventDefault(); void start(text); };
  return (
    <form className="finder" onSubmit={submit} role="search" onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); void read(e.dataTransfer.files[0]); }}>
      <div className={`finder__field ${problem ? "has-problem" : ""}`}>
        <Sparkle size={27} className="finder__spark" />
        <input ref={input} value={text} onChange={(e) => { setText(e.target.value); setProblem(null); }} maxLength={300}
          placeholder="Enter your research or project title..." aria-label="Research or project title" aria-keyshortcuts="/" aria-invalid={!!problem}
          aria-describedby={problem ? "finder-problem" : undefined} />
        <input ref={file} type="file" hidden accept=".pdf,.docx,.txt,.md,.markdown,.csv" onChange={(e) => void read(e.target.files?.[0])} />
        <button type="button" className="finder__tool" onClick={() => file.current?.click()} disabled={reading}
          aria-label="Upload a document with your title" title="Upload PDF, DOCX, TXT, Markdown or CSV">
          {reading ? <LoaderCircle className="spin" size={26} aria-hidden="true" /> : <CloudUpload size={27} strokeWidth={1.900} aria-hidden="true" />}</button>
        <button type="button" className="finder__tool" onClick={() => setShowDetails(!showDetails)} aria-expanded={showDetails}
          aria-controls="finder-details" aria-label="Add a project description or choose sources" title="Add a description or choose sources">
          <FileText size={26} strokeWidth={1.900} aria-hidden="true" /></button>
        <button type="submit" className="finder__go" disabled={sending} aria-label="Search for datasets">
          {sending || running ? <LoaderCircle className="spin" size={28} aria-hidden="true" /> : <SearchIcon size={29} strokeWidth={2.600} aria-hidden="true" />}</button>
      </div>
      {problem && <p className="finder__problem" id="finder-problem" role="alert"><CircleAlert size={16} aria-hidden="true" />{problem}</p>}
      {warnings.map((text) => <p className="finder__hint" key={text}>{text}</p>)}
      {showDetails && (
        <div className="finder__details" id="finder-details">
          <label htmlFor="description">Abstract or description <span className="muted">(optional, improves the match)</span></label>
          <textarea id="description" rows={4} maxLength={8000} value={description} onChange={(e) => setDescription(e.target.value)}
            placeholder="What should the data contain? Which place, period or size do you need?" />
          {usable.length > 1 && (
            <fieldset className="chooser"><legend>Sources to search</legend>
              {providers.map((p) => {
                const ready = usable.includes(p);
                return <label key={p.id} className="check"><input type="checkbox" checked={ready && !skipped.includes(p.id)} disabled={!ready}
                  onChange={(e) => { setProblem(null); setSkipped(e.target.checked ? skipped.filter((id) => id !== p.id) : [...skipped, p.id]); }} />{p.label}{!ready && <small>needs a key</small>}</label>;
              })}
            </fieldset>
          )}
        </div>
      )}
      <div className="samples">
        <span>Try a sample</span>
        {SAMPLES.map(({ text: sample, Icon, tone }) => (
          <button type="button" key={sample} className={`sample sample--${tone}`} disabled={sending}
            onClick={() => { setText(sample); setDescription(""); setSkipped([]); setShowDetails(false); setWarnings([]); void start(sample, "", undefined); }}><Icon size={20} aria-hidden="true" />{sample}</button>
        ))}
      </div>
    </form>
  );
}

const RUN: Record<string, [string, string]> = {
  success: ["Searched", "good"], partial: ["Partly searched", "warn"], failed: ["Failed", "bad"], unavailable: ["Paused", "bad"],
  not_configured: ["Needs a key", "idle"], pending: ["Waiting", "idle"], running: ["Searching", "live"], cancelled: ["Cancelled", "idle"],
};
const STATE: Record<string, [string, string]> = {
  configured: ["Ready", "idle"], queried: ["Connected", "good"], needs_configuration: ["Needs a key", "idle"], bundled: ["Built in", "good"],
  temporarily_unavailable: ["Unavailable", "bad"], not_implemented: ["Planned", "off"],
};

export function InsightsPanel({ search }: { search: Search | null }) {
  const live = isLive(search), data = search?.insights;
  return (
    <section className="panel panel--insights" aria-labelledby="insights">
      <h2 id="insights"><BarChart3 size={27} aria-hidden="true" />Search Insights<Sparkle size={20} className="panel__spark" /></h2>
      {!search && <p className="muted">Counts from your search appear here. They always show what was actually found.</p>}
      {live && <p className="muted">Counting begins when the sources have answered.</p>}
      {data && !live && (
        <ul>
          <li><Boxes size={20} aria-hidden="true" />{plural(data.retrieved, "dataset")} retrieved</li>
          <li><Target size={20} aria-hidden="true" />{plural(data.relevant, "relevant match", "relevant matches")}</li>
          <li><ShieldCheck size={20} aria-hidden="true" />{data.sources_ok} of {data.sources_total} sources answered</li>
          <li><PackageCheck size={20} aria-hidden="true" />{data.downloadable ? `${number(data.downloadable)} can be downloaded directly` : `${number(data.open_license)} with an open licence`}</li>
          {data.duplicates > 0 && <li><Copy size={20} aria-hidden="true" />{plural(data.duplicates, "duplicate")} merged</li>}
        </ul>
      )}
    </section>
  );
}

export function SourcesPanel({ search }: { search: Search | null }) {
  const { providers } = useShared();
  const [open, setOpen] = useState(false);
  const runs = new Map<string, ProviderRun>((search?.providers ?? []).map((run) => [run.provider, run]));
  const status = (id: string, state: string) => {
    const run = runs.get(id);
    return (run ? RUN[run.status] : STATE[state]) ?? ["Unknown", "idle"];
  };
  const shown = open ? providers : providers.slice(0, 4);
  return (
    <section className="panel panel--sources" aria-labelledby="sources">
      <h2 id="sources"><Layers size={27} aria-hidden="true" />Sources
        {providers.length > 4 && <button type="button" className="panel__more" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Show fewer" : `All ${providers.length}`}</button>}</h2>
      <ul className="sources">
        {shown.map((p) => {
          const [text, tone] = status(p.id, p.state);
          const run = runs.get(p.id);
          const detail = [p.description, run?.message, run?.status === "success" || run?.status === "partial"
            ? `${plural(run.result_count, "dataset")} returned${run.from_cache ? " (saved answer)" : ""}.` : null].filter(Boolean).join(" ");
          return (
            <li key={p.id}>
              <a href={p.homepage} target="_blank" rel="noreferrer" title={detail} aria-label={`${p.label}: ${text}. ${detail}`}>
                <span className={`source source--${tone}`}><ProviderMark id={p.id} /><i aria-hidden="true" /></span>{p.label}<small>{text}</small>
              </a>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

const TASKS = ["classification", "regression", "forecasting", "clustering", "anomaly_detection", "recommendation", "object_detection",
  "image_segmentation", "text_generation", "summarization", "translation", "question_answering", "named_entity_recognition",
  "speech_recognition", "reinforcement_learning"];
const MODALITIES = ["tabular", "text", "image", "audio", "video", "time_series", "geospatial", "graph", "multimodal"];
const options = (values: string[]): [string, string][] => [["", "Keep as understood"], ...values.map((v): [string, string] => [v, title(v)])];

export function RefineDialog({ search, onClose, onStarted }: { search: Search; onClose: () => void; onStarted: (search: Search) => void }) {
  const u = search.understanding;
  const [form, setForm] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const set = (key: string) => (value: string) => setForm((old) => ({ ...old, [key]: value }));
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const body: Record<string, string | number | string[]> = {};
    for (const [key, value] of Object.entries(form)) if (value.trim() && key !== "keywords") body[key] = key === "min_rows" ? Number(value) : value.trim();
    const keywords = (form.keywords ?? "").split(",").map((word) => word.trim()).filter(Boolean);
    if (keywords.some((word) => word.length < 2 || word.length > 60) || keywords.length > 6) { setProblem("Use up to six keywords of 2 to 60 characters, separated by commas."); return; }
    if (keywords.length) body.keywords = keywords;
    if (!Object.keys(body).length) { setProblem("Change at least one field first."); return; }
    setBusy(true);
    try { onStarted(await api.refine(search.id, body as Refinement)); onClose(); } catch (e) { setProblem((e as Error).message); setBusy(false); }
  };
  const field = (key: string, label: string, current: Attribute<string | number> | undefined, extra = {}) => (
    <label className="field"><span>{label}</span>
      <input value={form[key] ?? ""} onChange={(e) => set(key)(e.target.value)} placeholder={current?.value ? words(String(current.value)) : "Not known"} {...extra} /></label>
  );
  return (
    <Modal title="Refine the interpretation" onClose={onClose}>
      <p className="muted">Change only what is wrong. Answers already received are reused where they still apply.</p>
      <form className="form-grid" onSubmit={submit}>
        <label className="field field--wide"><span>Keywords to search for, separated by commas</span>
          <input value={form.keywords ?? ""} onChange={(e) => set("keywords")(e.target.value)} placeholder={u?.concepts.slice(0, 4).map((c) => c.name).join(", ")} /></label>
        {field("domain", "Research domain", u?.domain, { maxLength: 80 })}
        {field("target", "Prediction target", u?.target, { maxLength: 120 })}
        <Choice label={`Task (now: ${u?.task.value ? words(u.task.value) : "not known"})`} value={form.task ?? ""} options={options(TASKS)} onChange={set("task")} />
        <Choice label={`Data type (now: ${u?.modality.value ? words(u.modality.value) : "not known"})`} value={form.modality ?? ""} options={options(MODALITIES)} onChange={set("modality")} />
        {field("geography", "Place", u?.geography, { maxLength: 120 })}
        {field("time_period", "Time period", u?.time_period, { maxLength: 60 })}
        {field("min_rows", "Smallest useful number of records", u?.min_rows, { type: "number", min: 1, max: 10000000000, step: 1 })}
        {problem && <p className="finder__problem" role="alert">{problem}</p>}
        <div className="modal__actions"><button type="button" className="button button--quiet" onClick={onClose}>Cancel</button>
          <button type="submit" className="button button--primary" disabled={busy}>Search again</button></div>
      </form>
    </Modal>
  );
}

export function InterpretationPanel({ search, onStarted }: { search: Search; onStarted: (search: Search) => void }) {
  const [open, setOpen] = useState(false);
  const u = search.understanding;
  if (!u) return null;
  const rows: [string, Attribute<string | number>][] = [["Domain", u.domain], ["Task", u.task], ["Data type", u.modality], ["Target", u.target],
    ["Place", u.geography], ["Period", u.time_period], ["Records", u.min_rows]];
  return (
    <section className="panel panel--plain" aria-labelledby="interpretation">
      <h2 id="interpretation"><SlidersHorizontal size={23} aria-hidden="true" />How we read it
        <button type="button" className="panel__more" onClick={() => setOpen(true)} disabled={isLive(search)}>Refine</button></h2>
      <dl className="facts">
        {rows.filter(([, a], i) => i < 4 || a.value !== null).map(([label, a]) => (
          <div key={label} title={a.evidence ?? undefined}><dt>{label}</dt>
            <dd className={`is-${a.confidence}`}>{a.value === null ? "Not known" : typeof a.value === "number" ? `at least ${number(a.value)}` : title(a.value)}
              {a.confidence === "inferred" && <small>assumed</small>}</dd></div>
        ))}
      </dl>
      <p className="queries queries--panel"><span>Subjects</span>{u.concepts.slice(0, 4).map((c) => <code key={c.name}>{c.name}</code>)}</p>
      {u.hint && <p className="hint">{u.hint}</p>}
      {open && <RefineDialog search={search} onClose={() => setOpen(false)} onStarted={onStarted} />}
    </section>
  );
}

export function GapsPanel({ search, full }: { search: Search; full?: boolean }) {
  const gaps = search.gaps;
  if (!gaps) return null;
  const list = full ? gaps.gaps : gaps.gaps.slice(0, 3);
  return (
    <section className="panel panel--plain" aria-labelledby="gaps">
      <h2 id="gaps"><CircleAlert size={23} aria-hidden="true" />Research gaps</h2>
      <p>{gaps.headline}</p>
      {list.length > 0 && (
        <ul className="gaps">{list.map((g) => <li key={g.requirement} className={`gap--${g.severity}`}><strong>{g.requirement}</strong> {g.finding}{full && <em> {g.suggestion}</em>}</li>)}</ul>
      )}
      {full && gaps.collection_advice.map((text) => <p className="muted" key={text}>{text}</p>)}
      {full && gaps.not_searched.length > 0 && <p className="muted">Not searched: {gaps.not_searched.join(", ")}.</p>}
    </section>
  );
}

export function Progress({ search, onCancel }: { search: Search; onCancel: () => void }) {
  const share = Math.round((search.job?.progress ?? 0) * 100);
  return (
    <div className="progress" role="status">
      <div className="progress__head"><LoaderCircle className="spin" size={20} aria-hidden="true" /><span>{search.job?.stage ?? "Starting"}</span>
        <button type="button" className="button button--quiet button--small" onClick={onCancel}><X size={15} aria-hidden="true" />Cancel</button></div>
      <div className="progress__bar" role="progressbar" aria-valuenow={share} aria-valuemin={0} aria-valuemax={100} aria-label="Search progress"><span style={{ width: `${Math.max(3, share)}%` }} /></div>
      <ul className="progress__runs">
        {search.providers.map((run) => {
          const [text, tone] = RUN[run.status] ?? [run.status, "idle"];
          return <li key={run.provider} className={`run--${tone}`}>{run.label}<small>{run.status === "success" ? number(run.result_count) : text}</small></li>;
        })}
      </ul>
    </div>
  );
}

/** Which sources answered, in words. Shown when something did not go as planned. */
export function SourceNotice({ search, onRetry }: { search: Search; onRetry: () => void }) {
  const broken = search.providers.filter((run) => ["failed", "unavailable", "partial"].includes(run.status));
  if (!broken.length || isLive(search)) return null;
  const groups = new Map<string, string[]>();
  for (const run of broken) {
    const key = `${run.status === "partial" ? "Partly answered" : "No answer"}|${run.message ?? "The reason is not known."}`;
    groups.set(key, [...(groups.get(key) ?? []), run.label]);
  }
  return (
    <div className="notice" role="status">
      <CircleAlert size={20} aria-hidden="true" />
      <span>{[...groups].map(([key, names]) => { const [state, reason] = key.split("|"); return <span key={key}><b>{state}:</b> {names.join(", ")}. {reason} </span>; })}
        The results below come from the sources that answered.</span>
      <button type="button" className="button button--quiet button--small" onClick={onRetry}>Try again</button>
    </div>
  );
}

export function useStartSearch() {
  const navigate = useNavigate();
  const { setLatest } = useShared();
  return (search: Search, to: "discover" | "results" = "discover") => {
    setLatest(search.id);
    navigate(to === "discover" ? "/" : `/search/${search.id}`);
  };
}
