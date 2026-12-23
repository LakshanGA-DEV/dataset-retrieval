import { SlidersVertical } from "lucide-react";
import { useState } from "react";
import { api, type Result, type Search } from "../api";
import { useShared } from "../state";
import { Modal } from "./ui";

/** Steps from 0 to 10. The standard values are the documented weights, divided by five. */
const PARTS: [key: string, label: string, help: string, standard: number][] = [
  ["relevance", "Project relevance", "Covers the subject", 5],
  ["task", "Task compatibility", "Supports your task", 4],
  ["schema", "Data type and columns", "Has the right shape", 3],
  ["quality", "Data quality", "Only known after an inspection", 3],
  ["sufficiency", "Size and coverage", "Enough records, right place", 2],
  ["documentation", "Documentation", "Explained and citable", 1],
  ["freshness", "Freshness", "Recently updated", 1],
  ["access", "Access and licence", "Easy to get and reuse", 1],
];
type Steps = Record<string, number>;
const STANDARD: Steps = Object.fromEntries(PARTS.map(([key, , , step]) => [key, step]));
const PRESETS: [string, Steps][] = [
  ["Standard", STANDARD],
  ["Enough data", { ...STANDARD, sufficiency: 10 }],
  ["Checked quality", { ...STANDARD, quality: 10 }],
  ["Easy to reuse", { ...STANDARD, access: 8, documentation: 6 }],
  ["Up to date", { ...STANDARD, freshness: 10 }],
];
const same = (a: Steps, b: Steps) => PARTS.every(([key]) => a[key] === b[key]);

export function PrioritiesButton({ search, onChanged }: { search: Search; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const custom = !!search.request?.weights;
  return (
    <>
      <button type="button" className={`pill-button ${custom ? "is-active" : ""}`} onClick={() => setOpen(true)}>
        <SlidersVertical size={19} aria-hidden="true" />Priorities{custom && <span className="sr-only">, changed by you</span>}
      </button>
      {open && <PrioritiesDialog search={search} onClose={() => setOpen(false)} onChanged={onChanged} />}
    </>
  );
}

export function PrioritiesDialog({ search, onClose, onChanged }: { search: Search; onClose: () => void; onChanged: (results: Result[]) => void }) {
  const { notify } = useShared();
  const saved = search.request?.weights;
  const [steps, setSteps] = useState<Steps>(saved ? { ...STANDARD, ...saved } : STANDARD);
  const [busy, setBusy] = useState(false);
  const total = PARTS.reduce((sum, [key]) => sum + (steps[key] ?? 0), 0);
  const save = async () => {
    setBusy(true);
    try {
      onChanged(await api.setWeights(search.id, same(steps, STANDARD) ? null : steps));
      notify("success", "Results are ordered by your priorities.");
      onClose();
    } catch (e) { notify("error", (e as Error).message); setBusy(false); }
  };
  return (
    <Modal title="What matters most to you?" onClose={onClose}>
      <p className="muted">This changes the order of the results you already have. The evidence behind each part stays the same.</p>
      <div className="presets" role="group" aria-label="Starting points">
        {PRESETS.map(([name, values]) => <button type="button" key={name} className="chip" aria-pressed={same(steps, values)} onClick={() => setSteps(values)}>{name}</button>)}
      </div>
      <div className="weights">
        {PARTS.map(([key, label, help]) => {
          const share = total ? Math.round(((steps[key] ?? 0) / total) * 100) : 0;
          return (
            <label key={key} className="weight"><span>{label}<small>{help}</small></span>
              <input type="range" min={0} max={10} step={1} value={steps[key] ?? 0} aria-valuetext={`${share} percent of the score`}
                onChange={(e) => setSteps({ ...steps, [key]: Number(e.target.value) })} />
              <output>{share}%</output></label>
          );
        })}
      </div>
      {total === 0 && <p className="finder__problem" role="alert">Give at least one part some weight.</p>}
      <div className="modal__actions"><button type="button" className="button button--quiet" onClick={onClose}>Cancel</button>
        <button type="button" className="button button--primary" disabled={busy || total === 0} onClick={() => void save()}>Apply</button></div>
    </Modal>
  );
}
