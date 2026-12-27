import { Check, Copy, NotebookPen } from "lucide-react";
import { useState } from "react";
import type { LoadingCode } from "../api";
import { useShared } from "../state";

function CopyButton({ text, label }: { text: string; label: string }) {
  const { notify } = useShared();
  const [done, setDone] = useState(false);
  const copy = () => {
    // The clipboard is missing on plain HTTP addresses other than localhost.
    const work = navigator.clipboard?.writeText(text) ?? Promise.reject(new Error("no clipboard"));
    work.then(() => { setDone(true); window.setTimeout(() => setDone(false), 1800); },
      () => notify("info", "Copying is blocked here. Select the text and copy it yourself."));
  };
  return <button type="button" className="button button--quiet button--small" onClick={copy} aria-label={label}>
    {done ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}{done ? "Copied" : "Copy"}</button>;
}

export function LoadInPython({ examples, notebook }: { examples: LoadingCode[]; notebook: string }) {
  const [index, setIndex] = useState(0);
  const chosen = examples[index] ?? examples[0];
  if (!chosen) return null;
  return (
    <section className="panel panel--plain" aria-labelledby="load"><h2 id="load">Load it in Python</h2>
      {examples.length > 1 && (
        <div className="presets" role="group" aria-label="Library">
          {examples.map((example, i) => <button type="button" className="chip" key={example.title} aria-pressed={example === chosen} onClick={() => setIndex(i)}>{example.title}</button>)}
        </div>
      )}
      <div className="code"><header><span>Install</span><CopyButton text={chosen.install} label="Copy the install command" /></header><pre><code>{chosen.install}</code></pre></div>
      <div className="code"><header><span>{chosen.title}</span><CopyButton text={chosen.code} label="Copy the code" /></header><pre><code>{chosen.code}</code></pre></div>
      <div className="starter"><a className="button button--quiet" href={notebook} download><NotebookPen size={17} aria-hidden="true" />Starter notebook</a>
        <p className="muted">A Jupyter notebook that loads this data, checks it, splits it safely and trains a first baseline.</p></div>
      <p className="muted">The data comes from the library or its publisher, not from DataFindr. Check the licence before you reuse it.</p>
    </section>
  );
}
