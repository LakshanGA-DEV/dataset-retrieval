/** Sorting and filtering shared by the Discover and Results pages. */
import { ChevronDown, Filter } from "lucide-react";
import { useMemo, useState } from "react";
import type { Result } from "../api";
import { Choice, Popover } from "../components/ui";
import { title } from "../format";

export type Sort = "best" | "suitability" | "relevance" | "quality" | "rows" | "updated";
export const SORTS: [Sort, string][] = [["best", "Best match"], ["suitability", "Suitability"], ["relevance", "Relevance"],
  ["quality", "Data quality"], ["rows", "Most records"], ["updated", "Last updated"]];
export interface Filters { provider: string; modality: string; license: string; access: string; minimum: string; inspected: boolean }
export const NO_FILTERS: Filters = { provider: "", modality: "", license: "", access: "", minimum: "", inspected: false };

export function apply(results: Result[], filters: Filters, sort: Sort): Result[] {
  const kept = results.filter(({ dataset: d, evaluation: e }) =>
    (!filters.provider || d.provider === filters.provider) && (!filters.modality || d.modalities.includes(filters.modality))
    && (!filters.license || d.license.category === filters.license) && (!filters.access || d.access === filters.access)
    && (!filters.minimum || e.overall >= Number(filters.minimum)) && (!filters.inspected || d.inspection !== "metadata_only"));
  const key: Record<Sort, (r: Result) => number | null> = {
    best: (r) => -r.rank, suitability: (r) => r.evaluation.overall, relevance: (r) => r.evaluation.relevance,
    quality: (r) => r.evaluation.quality, rows: (r) => r.dataset.rows,
    updated: (r) => (r.dataset.updated_at ? Date.parse(r.dataset.updated_at) : null),
  };
  // Unknown values always go last, never in the middle as if they were zero.
  return [...kept].sort((a, b) => {
    const x = key[sort](a), y = key[sort](b);
    if (x === null || y === null) return x === y ? a.rank - b.rank : x === null ? 1 : -1;
    return y - x || a.rank - b.rank;
  });
}

export function useResultList(results: Result[] | null, initial: Sort = "best") {
  const [filters, setFilters] = useState(NO_FILTERS);
  const [sort, setSort] = useState<Sort>(initial);
  const shown = useMemo(() => apply(results ?? [], filters, sort), [results, filters, sort]);
  const active = Object.values(filters).filter(Boolean).length;
  return { filters, setFilters, sort, setSort, shown, active };
}
type List = ReturnType<typeof useResultList>;

const unique = (values: string[]) => [...new Set(values)].sort();
const some = (label: string, values: string[], name: (v: string) => string = title): [string, string][] =>
  [["", label], ...values.map((v): [string, string] => [v, name(v)])];

export function FilterFields({ results, list }: { results: Result[]; list: List }) {
  const { filters, setFilters, active } = list;
  const set = (key: keyof Filters) => (value: string) => setFilters({ ...filters, [key]: value });
  const labels = new Map(results.map((r) => [r.dataset.provider, r.dataset.provider_label]));
  return (
    <div className="filters">
      <Choice label="Source" value={filters.provider} onChange={set("provider")} options={some("All sources", unique(results.map((r) => r.dataset.provider)), (v) => labels.get(v) ?? v)} />
      <Choice label="Data type" value={filters.modality} onChange={set("modality")} options={some("All data types", unique(results.flatMap((r) => r.dataset.modalities)))} />
      <Choice label="Licence" value={filters.license} onChange={set("license")} options={some("All licences", unique(results.map((r) => r.dataset.license.category)))} />
      <Choice label="Access" value={filters.access} onChange={set("access")} options={some("Any access", unique(results.map((r) => r.dataset.access)))} />
      <Choice label="Suitability" value={filters.minimum} onChange={set("minimum")} options={[["", "Any score"], ["0.5", "50% or more"], ["0.7", "70% or more"], ["0.85", "85% or more"]]} />
      <label className="check"><input type="checkbox" checked={filters.inspected} onChange={(e) => setFilters({ ...filters, inspected: e.target.checked })} />Inspected files only</label>
      {active > 0 && <button type="button" className="button button--quiet button--small" onClick={() => setFilters(NO_FILTERS)}>Clear filters</button>}
    </div>
  );
}

export function Toolbar({ results, list }: { results: Result[]; list: List }) {
  const current = SORTS.find(([key]) => key === list.sort)?.[1];
  return (
    <div className="toolbar">
      <Popover label={list.active ? `Filters, ${list.active} active` : "Filters"} className={`pill-button ${list.active ? "is-active" : ""}`}
        trigger={<><Filter size={20} aria-hidden="true" />Filters{list.active > 0 && <em>{list.active}</em>}</>}>{() => <FilterFields results={results} list={list} />}</Popover>
      <Popover label={`Sort by ${current}`} className="pill-button pill-button--sort" trigger={<>{current}<ChevronDown size={18} aria-hidden="true" /></>}>
        {(close) => (
          <ul className="menu">{SORTS.map(([key, text]) => (
            <li key={key}><button type="button" aria-pressed={list.sort === key} onClick={() => { list.setSort(key); close(); }}>{text}</button></li>))}
            <li className="menu__note">Best match also counts how much evidence there is, so its order can differ from the suitability score.</li></ul>
        )}
      </Popover>
    </div>
  );
}
