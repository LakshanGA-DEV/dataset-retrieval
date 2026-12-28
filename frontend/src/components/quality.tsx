import { useState } from "react";
import type { Column, Preparation, Profile } from "../api";
import { bytes, dateTime, figure, number, percent, words } from "../format";
import { Bars, Histogram, RelationTable } from "./charts";
import { Choice } from "./ui";

/** Above this strength two columns carry almost the same information. The server uses the same limit. */
const SAME = 0.97;
const SHOWN = 8;

function strongest(values: (number | null)[][]) {
  const best = values.map((row) => Math.max(0, ...row.map((value) => value ?? 0)));
  return best.indexOf(Math.max(...best));
}

/** Which columns go together, starting with the column to predict when it is known. */
export function Relationships({ profile }: { profile: Profile }) {
  const table = profile.relations;
  const target = profile.target_column ?? null;
  const start = table ? (target && table.columns.includes(target) ? target : table.columns[strongest(table.values)] ?? "") : "";
  const [chosen, setChosen] = useState(start);
  if (!table) return null;
  const row = table.values[table.columns.indexOf(chosen)] ?? [];
  const pairs = table.columns.map((label, i) => ({ label, value: row[i] ?? null }))
    .filter((pair): pair is { label: string; value: number } => pair.value !== null && pair.label !== chosen).sort((a, b) => b.value - a.value);
  const same = pairs.filter((pair) => pair.value >= SAME).map((pair) => pair.label);
  return (
    <section className="panel panel--plain relations" aria-labelledby="relations"><h2 id="relations">Relationships between columns</h2>
      <Choice label={chosen === target ? "Column (the one to predict)" : "Column"} value={chosen} onChange={setChosen} options={table.columns.map((name): [string, string] => [name, name])} />
      {pairs.length > 0 ? <Bars unit="Strength from 0 to 1" tone="violet" show={(value) => value.toFixed(2)} data={pairs.slice(0, SHOWN)} />
        : <p className="muted">There are too few complete rows to compare this column.</p>}
      {same.length > 0 && <p className="note note--warn">{chosen === target
        ? `${same.join(", ")} almost repeats “${chosen}”. A model that sees it would look perfect without learning anything, so check it before you train.`
        : `${same.join(", ")} carries almost the same information as “${chosen}”. One of them is usually enough.`}</p>}
      <details className="breakdown"><summary>All {table.columns.length} columns in one table</summary><RelationTable columns={table.columns} values={table.values} /></details>
      <p className="muted">0 means no relation, 1 means one column can be worked out from the other. A strong relation is not proof of a cause.
        {table.sampled && ` Measured on a sample of ${number(table.rows)} rows.`}{table.left_out > 0 && ` ${table.left_out === 1 ? "One column is" : `${table.left_out} columns are`} left out, such as identifiers and free text.`}</p>
    </section>
  );
}

/** Notes that need more than the name of the issue. */
const NOTES: Record<string, string> = {
  grouped_digits: "digits grouped as in 1,500", numbers_with_units: "values with a currency or percent sign", decimal_comma: "decimal commas as in 1,5",
};

function ColumnCard({ column, rows }: { column: Column; rows: number }) {
  const stats = column.stats;
  const gaps = Object.entries(column.placeholders ?? {});
  const issues = column.issues.filter((issue) => issue !== "hidden_gaps" && issue !== "possible_code_for_unknown")
    .map((issue) => NOTES[issue] ?? words(issue));
  return (
    <article className="column"><header><h4>{column.name}</h4><span className="tag">{words(column.type)}</span></header>
      <p className="muted">{column.missing ? `${number(column.missing)} missing (${percent(column.missing_share, 1)})` : "No missing values"}, {number(column.unique)} unique{column.outliers ? `, ${number(column.outliers)} outliers (IQR rule)` : ""}</p>
      {column.histogram.length > 0 ? <Histogram data={column.histogram} name={column.name} />
        : column.top_values.length > 0 ? <Bars unit="Rows" total={rows} data={column.top_values.slice(0, 5).map((v) => ({ label: String(v.value), value: v.count }))} /> : null}
      {stats?.mean !== undefined && <p className="column__stats">mean {figure(stats.mean)}, median {figure(stats.median)}, sd {figure(stats.std)}</p>}
      {gaps.length > 0 && <p className="column__issues">{gaps.map(([mark, count]) => `“${mark}” stands for a missing value in ${number(count)} rows`).join(", ")}</p>}
      {column.code_for_unknown !== undefined && <p className="column__issues">{figure(column.code_for_unknown)} may be a code for “unknown”</p>}
      {issues.length > 0 && <p className="column__issues">{issues.join(", ")}</p>}
    </article>
  );
}

/** Everything an inspection found. Used for datasets from a source and for a file of your own. */
export function Quality({ profile, provider, preprocessing }: { profile: Profile; provider: number | null; preprocessing: Preparation[] }) {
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
      <Relationships key={profile.sha256} profile={profile} />
      <section className="panel panel--plain"><h2>Columns</h2><div className="column-grid">{shown.map((c, i) => <ColumnCard key={`${c.name}${i}`} column={c} rows={profile.rows} />)}</div>
        {profile.columns.length > 9 && <button type="button" className="button button--quiet" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${profile.columns.length} columns`}</button>}</section>
      {preprocessing.length > 0 && <section className="panel panel--plain"><h2>Suggested preparation</h2><ol className="steps">{preprocessing.map((s) => <li key={s.step}><strong>{s.step}</strong> {s.why}</li>)}</ol><p className="muted">These are suggestions. DataFindr never changes the data.</p></section>}
    </>
  );
}
