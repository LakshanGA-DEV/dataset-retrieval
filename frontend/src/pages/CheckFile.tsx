import { CircleAlert, FileCheck2, FileUp, LoaderCircle, NotebookPen } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { api, type FileCheck } from "../api";
import { Quality } from "../components/quality";
import { ScoreRing } from "../components/ui";
import { bytes, plural } from "../format";
import { useShared, useTitle } from "../state";

const ACCEPT = ".csv,.tsv,.txt,.data,.json,.jsonl,.ndjson,.parquet,.xlsx,.arff,.zip,.gz";

const saveNotebook = (text: string, name: string) => {
  const url = URL.createObjectURL(new Blob([text], { type: "application/x-ipynb+json" }));
  Object.assign(document.createElement("a"), { href: url, download: `${name.replace(/\.[^.]*$/, "")}-starter.ipynb` }).click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
};

/** The same inspection as for published datasets, for a table the visitor already has. */
export default function CheckFile() {
  useTitle("Check your own file");
  const { config } = useShared();
  const [file, setFile] = useState<File | null>(null);
  const [project, setProject] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [result, setResult] = useState<FileCheck | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const limit = config?.max_upload_bytes;
  const choose = (chosen: File | undefined) => {
    if (!chosen) return;
    setResult(null);
    const large = limit !== undefined && chosen.size > limit;
    setFile(large ? null : chosen);
    setProblem(large ? `${chosen.name} is larger than ${Math.round(limit / 1048576)} MB.` : null);
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!file) { setProblem("Choose a file first."); return; }
    setBusy(true);
    setProblem(null);
    try { setResult(await api.check(file, project)); } catch (e) { setResult(null); setProblem((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="page">
      <header className="page__head"><div><h1>Check your own file</h1><p>The same inspection as for published datasets, for a table you already have.</p></div></header>
      <div className="split">
        <div>
          <section className="panel panel--plain" aria-label="Your file">
            <form className="own-file" onSubmit={(e) => void submit(e)} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); choose(e.dataTransfer.files[0]); }}>
              <input ref={picker} type="file" hidden accept={ACCEPT} aria-label="Data file" onChange={(e) => { choose(e.target.files?.[0]); e.target.value = ""; }} />
              <button type="button" className="own-file__drop" onClick={() => picker.current?.click()}><FileUp size={30} strokeWidth={1.600} aria-hidden="true" />
                <strong>{file ? file.name : "Choose a file or drop it here"}</strong>
                <small>{file ? `${bytes(file.size)}. Press to choose another.` : `CSV, TSV, JSON, Parquet, Excel or ARFF, also zipped${limit ? `, up to ${Math.round(limit / 1048576)} MB` : ""}`}</small></button>
              <label className="field"><span>Project title (optional, to find the column you want to predict)</span>
                <input value={project} maxLength={300} onChange={(e) => setProject(e.target.value)} placeholder="Customer churn prediction" /></label>
              {problem && <p className="finder__problem" role="alert"><CircleAlert size={16} aria-hidden="true" />{problem}</p>}
              <button type="submit" className="button button--primary" disabled={busy}>
                {busy ? <LoaderCircle className="spin" size={18} aria-hidden="true" /> : <FileCheck2 size={18} aria-hidden="true" />}{busy ? "Reading the file" : "Check this file"}</button>
            </form>
          </section>
          {result && <Quality profile={result.profile} provider={null} preprocessing={result.preprocessing} />}
        </div>
        <aside className="side" aria-label="Result">
          {result && (
            <section className="panel panel--insights own-file__score" role="status"><h2>Data quality</h2>
              <ScoreRing value={result.quality} label="Gaps, repeats and types" size={104} />
              <ul className="reasons">{result.reasons.map((text) => <li key={text}>{text}</li>)}</ul>
              {result.expected.length > 0 && <p>{plural(result.recognised.length, "column")} of the {result.expected.length} a project like yours usually needs
                {result.recognised.length > 0 ? `: ${result.recognised.join(", ")}.` : "."}</p>}
            </section>
          )}
          {result?.notebook && (
            <section className="panel panel--plain"><h2>Start working</h2>
              <p>A Jupyter notebook that loads this file the right way, cleans it, splits it safely and trains a first baseline.</p>
              <button type="button" className="button button--quiet own-file__notebook" onClick={() => saveNotebook(result.notebook!, result.profile.file_name)}><NotebookPen size={17} aria-hidden="true" />Starter notebook</button></section>
          )}
          <section className="panel panel--plain"><h2>What happens to your file</h2>
            <p>It is read once on this server, in a separate process with strict limits, and then deleted. Nothing about it is stored or shared.</p>
            <p className="muted">The score describes the table itself. It does not say how accurate a model will be.</p></section>
        </aside>
      </div>
    </div>
  );
}
