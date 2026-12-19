import type { KpiItem } from '../data/dashboardData';

interface KpiRowProps {
  items: KpiItem[];
}

/**
 * Single-row summary metrics strip (four 263x106px cards with 12px gap).
 */
export function KpiRow({ items }: KpiRowProps) {
  return (
    <section className="kpi-row" aria-label="Key Performance Indicators">
      {items.map((item) => (
        <article key={item.id} className="kpi-card">
          <span className="kpi-label">{item.label}</span>
          <span className="kpi-value">{item.value}</span>
          <span className="kpi-note">{item.note}</span>
        </article>
      ))}
    </section>
  );
}
