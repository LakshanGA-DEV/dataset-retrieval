/** Small charts for real inspection and search data. Each has a text alternative and value tooltips. */
import { number } from "../format";

const short = (value: number) =>
  new Intl.NumberFormat("en", { notation: Math.abs(value) >= 10000 ? "compact" : "standard", maximumSignificantDigits: 4 }).format(value);

export function Histogram({ data, name }: { data: { from: number; to: number; count: number }[]; name: string }) {
  if (!data.length) return null;
  const top = Math.max(...data.map((bar) => bar.count));
  const first = data[0]!, last = data[data.length - 1]!;
  return (
    <figure className="histogram" aria-label={`Distribution of ${name} from ${short(first.from)} to ${short(last.to)}, highest bar ${number(top)} rows`}>
      <div className="histogram__bars" aria-hidden="true">
        {data.map((bar) => (
          <span key={bar.from} style={{ height: `${Math.max(bar.count ? 3 : 0, (bar.count / top) * 100)}%` }}
            title={`${short(bar.from)} to ${short(bar.to)}: ${number(bar.count)} rows`} />
        ))}
      </div>
      <figcaption aria-hidden="true"><span>{short(first.from)}</span><span>{short(last.to)}</span></figcaption>
    </figure>
  );
}

export function Bars({ data, unit, total, tone = "teal", show = number }: {
  data: { label: string; value: number }[]; unit: string; total?: number; tone?: "teal" | "violet"; show?: (value: number) => string;
}) {
  const top = Math.max(...data.map((row) => row.value), 1);
  return (
    <table className={`bars bars--${tone}`}>
      <colgroup><col className="bars__name" /><col /><col className="bars__number" /></colgroup>
      <thead className="sr-only"><tr><th>Value</th><td /><th>{unit}</th></tr></thead>
      <tbody>
        {data.map((row) => (
          <tr key={row.label}>
            <th scope="row" title={row.label}>{row.label}</th>
            <td><span className="bars__track"><span style={{ width: `${(row.value / top) * 100}%` }} /></span></td>
            <td className="bars__value">{show(row.value)}{total ? <small> {((row.value / total) * 100).toFixed(1)}%</small> : null}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Strength of the relation between each pair of columns. Every cell holds its value as text. */
export function RelationTable({ columns, values }: { columns: string[]; values: (number | null)[][] }) {
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- a scrolling region must be reachable by keyboard
    <div className="table-wrap relation-table" tabIndex={0} role="region" aria-label="Strength of the relation between all columns">
      <table>
        <thead><tr><td />{columns.map((name, i) => <th key={i} scope="col"><span title={name}>{name}</span></th>)}</tr></thead>
        <tbody>
          {columns.map((name, r) => (
            <tr key={r}><th scope="row" title={name}>{name}</th>
              {columns.map((other, c) => {
                const value = values[r]?.[c] ?? null;
                if (r === c) return <td key={c} className="relation-table__same"><span className="sr-only">same column</span></td>;
                return <td key={c} title={`${name} and ${other}: ${value === null ? "cannot be compared" : value.toFixed(2)}`}
                  style={value === null ? undefined : { background: `rgb(56 240 208 / ${(value * 46).toFixed(0)}%)` }}>{value === null ? "–" : value.toFixed(2)}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Grouped scores for a comparison: one cluster per metric, one colour per dataset. */
export function ScoreGroups({ metrics, series }: { metrics: string[]; series: { name: string; values: (number | null)[] }[] }) {
  return (
    <figure className="groups">
      <figcaption className="groups__legend">
        {series.map((item, i) => <span key={item.name}><i className={`series-${i}`} />{item.name}</span>)}
      </figcaption>
      <div className="groups__plot">
        <div className="groups__axis" aria-hidden="true"><span>100%</span><span>50%</span><span>0%</span></div>
        {metrics.map((metric, m) => (
          <div className="groups__cluster" key={metric}>
            <div className="groups__bars">
              {series.map((item, i) => {
                const value = item.values[m] ?? null;
                const text = `${item.name}, ${metric}: ${value === null ? "not known" : `${Math.round(value * 100)}%`}`;
                return value === null
                  ? <span key={item.name} className="groups__none" role="img" aria-label={text} title={text}>?</span>
                  : <span key={item.name} className={`groups__bar series-${i}`} role="img" aria-label={text} title={text}
                      style={{ height: `${Math.max(1, value * 100)}%` }} />;
              })}
            </div>
            <span className="groups__label">{metric}</span>
          </div>
        ))}
      </div>
    </figure>
  );
}
