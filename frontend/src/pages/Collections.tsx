import { Download, FolderPlus, Pencil, Search as SearchIcon, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Collection } from "../api";
import { DatasetCard, PickBox } from "../components/dataset";
import { Confirm, Modal, Popover, State } from "../components/ui";
import { date, plural } from "../format";
import { useLoad, useShared, useTitle } from "../state";

function NameDialog({ current, onClose, onDone }: { current?: Collection; onClose: () => void; onDone: () => void }) {
  const [name, setName] = useState(current?.name ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      if (current) await api.renameCollection(current.id, name.trim()); else await api.createCollection(name.trim());
      onDone(); onClose();
    } catch (e) { setProblem((e as Error).message); }
  };
  return (
    <Modal title={current ? "Rename collection" : "New collection"} onClose={onClose}>
      <form onSubmit={submit}><label className="field"><span>Name</span><input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} /></label>
        {problem && <p className="finder__problem" role="alert">{problem}</p>}
        <div className="modal__actions"><button type="submit" className="button button--primary" disabled={!name.trim()}>{current ? "Rename" : "Create"}</button></div></form>
    </Modal>
  );
}

function Note({ collection, datasetId, note, onDone }: { collection: string; datasetId: string; note: string; onDone: () => void }) {
  const { notify } = useShared();
  const [text, setText] = useState(note);
  const save = () => { if (text.trim() !== note) api.saveItem(collection, datasetId, { note: text }).then(() => { notify("success", "Note saved."); onDone(); }, (e: Error) => notify("error", e.message)); };
  return <input className="note-input" value={text} maxLength={500} placeholder="Add a note" aria-label="Note" onChange={(e) => setText(e.target.value)} onBlur={save} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />;
}

export default function Collections() {
  useTitle("Collections");
  const { notify } = useShared();
  const { data, error, reload } = useLoad(api.collections, "collections");
  const [query, setQuery] = useState("");
  const [naming, setNaming] = useState<Collection | "new" | null>(null);
  const [removing, setRemoving] = useState<Collection | null>(null);
  const wanted = query.trim().toLowerCase();
  const fits = (text: string | null) => (text ?? "").toLowerCase().includes(wanted);
  const shown = (data ?? []).map((c) => ({ ...c, items: fits(c.name) ? c.items : c.items.filter((i) => fits(i.dataset.name) || fits(i.note) || fits(i.dataset.description)) }))
    .filter((c) => !wanted || c.items.length > 0 || fits(c.name));
  return (
    <div className="page">
      <header className="page__head"><div><h1>Collections</h1><p>Datasets you saved, grouped by project.</p></div>
        <button type="button" className="button button--primary" onClick={() => setNaming("new")}><FolderPlus size={18} aria-hidden="true" />New collection</button></header>
      {error && <State kind="error" title={error}><button type="button" className="button button--quiet" onClick={reload}>Try again</button></State>}
      {!data && !error && <State kind="loading" title="Loading your collections" />}
      {data && data.length > 0 && <label className="searchbox searchbox--wide"><SearchIcon size={19} aria-hidden="true" /><input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search your collections" aria-label="Search your collections" /></label>}
      {data?.length === 0 && <State kind="empty" title="No collections yet">Use the bookmark on any dataset, or create a collection first.</State>}
      {wanted && shown.length === 0 && data && <State kind="empty" title="Nothing saved fits this search" />}
      {shown.map((c) => (
        <section className="collection" key={c.id} aria-label={c.name}>
          <header><h2>{c.name}</h2><span className="muted">{plural(c.items.length, "dataset")}, created {date(c.created_at)}</span>
            {c.items.length > 0 && <Popover label={`Export ${c.name}`} className="button button--quiet" trigger={<><Download size={16} aria-hidden="true" />Export</>}>
              {(close) => <ul className="menu">{[["md", "Report (Markdown)"], ["csv", "Table (CSV)"], ["bib", "Citations (BibTeX)"]].map(([key, text]) => (
                <li key={key}><a href={`/api/collections/${c.id}/report?format=${key}`} download onClick={close}>{text}</a></li>))}</ul>}</Popover>}
            <button type="button" className="icon-button" onClick={() => setNaming(c)} aria-label={`Rename ${c.name}`}><Pencil size={17} /></button>
            <button type="button" className="icon-button" onClick={() => setRemoving(c)} aria-label={`Delete ${c.name}`}><Trash2 size={17} /></button></header>
          {c.items.length === 0 && <p className="muted">This collection is empty. <Link to="/">Find datasets</Link></p>}
          {c.items.map((item) => (
            <div className="explorer-row" key={item.dataset.id}>
              <DatasetCard dataset={item.dataset} searchId={item.search_id} onSaved={reload} />
              <div className="row-tools"><Note key={item.note} collection={c.id} datasetId={item.dataset.id} note={item.note} onDone={reload} /><PickBox dataset={item.dataset} searchId={item.search_id} /></div>
            </div>
          ))}
        </section>
      ))}
      {naming && <NameDialog current={naming === "new" ? undefined : naming} onClose={() => setNaming(null)} onDone={reload} />}
      {removing && <Confirm title={`Delete “${removing.name}”?`} text="The collection and its notes are removed. The datasets stay in the Explorer." action="Delete collection" onClose={() => setRemoving(null)}
        onConfirm={() => api.removeCollection(removing.id).then(reload, (e: Error) => notify("error", e.message))} />}
    </div>
  );
}
