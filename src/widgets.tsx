import type { ReactNode } from "react";
import { Plus } from "lucide-react";

export type TableRow = ReactNode[];

export function Table({ columns, rows }: { columns: string[]; rows: TableRow[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>{row.map((cell, cellIndex) => <td key={cellIndex}>{cell}</td>)}</tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p className="muted py-10 text-center">موردی برای نمایش وجود ندارد.</p>}
    </div>
  );
}

export function AddButton({ label, open }: { label: string; open: () => void }) {
  return <button className="btn primary" onClick={open}><Plus size={18} />{label}</button>;
}

export function KpiGrid({ items }: { items: { label: string; value: ReactNode; note?: ReactNode }[] }) {
  return (
    <div className="kpi-grid">
      {items.map((item) => (
        <div className="kpi-card panel" key={item.label}>
          <span>{item.label}</span>
          <strong>{item.value}</strong>
          {item.note && <small>{item.note}</small>}
        </div>
      ))}
    </div>
  );
}

export function BarChart({
  title,
  labels,
  values,
  highlight,
  unit = 1,
}: {
  title: string;
  labels: string[];
  values: number[];
  highlight?: number | null;
  unit?: number;
}) {
  const max = Math.max(...values, 0);
  return (
    <div className="chart-card panel">
      <h3>{title}</h3>
      {max <= 0 ? <p className="muted chart-empty">هنوز داده‌ای ثبت نشده است</p> : (
        <div className="bar-chart" dir="rtl">
          {labels.map((label, index) => {
            const value = values[index] ?? 0;
            return (
              <div className="bar-column" key={`${label}-${index}`} title={`${label}: ${value}`}>
                <span className="bar-value">{value ? `${Math.round(value / unit * 10) / 10}` : ""}</span>
                <div className="bar-track">
                  <i className={highlight === index ? "highlight" : ""} style={{ height: `${Math.max(value / max * 100, value ? 3 : 0)}%` }} />
                </div>
                <small>{label}</small>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function StatusBadge({ label, color }: { label: string; color: string }) {
  return <span className="status-badge" style={{ color, borderColor: color }}>{label}</span>;
}

export function LineChart({
  title,
  current,
  previous,
  length,
}: {
  title: string;
  current: number[];
  previous: number[];
  length: number;
}) {
  const max = Math.max(1, ...current, ...previous);
  const point = (values: number[], index: number) => {
    const x = length <= 1 ? 0 : index / (length - 1) * 600;
    const y = 150 - values[index] / max * 130;
    return `${x},${y}`;
  };
  const points = (values: number[]) => values.map((_, index) => point(values, index)).join(" ");
  return (
    <div className="chart-card panel line-chart-card">
      <h3>{title}</h3>
      <div className="line-legend"><span className="current">این ماه</span><span className="previous">ماه قبل</span></div>
      <svg className="line-chart" viewBox="0 0 600 160" role="img" aria-label={title} style={{ direction: "ltr" }}>
        <line x1="0" y1="150" x2="600" y2="150" className="chart-axis" />
        <polyline points={points(previous)} className="previous-line" />
        <polyline points={points(current)} className="current-line" />
      </svg>
      <div className="line-days" dir="rtl"><span>۱</span><span>{length}</span></div>
    </div>
  );
}
