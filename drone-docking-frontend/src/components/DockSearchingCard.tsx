import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';
import { Card } from './Card';
import { ProgressBar } from './ProgressBar';

interface DockSearchingCardProps {
  data: DashboardData['dockSearching'];
}

export function DockSearchingCard({
  data,
}: DockSearchingCardProps) {
  const headerVariant =
    data.badge === 'API DATA'
      ? 'green'
      : data.badge === 'NO DATA'
        ? 'amber'
        : 'blue';

  const statusVariant =
    data.statusBadge === 'DETECTED'
      ? 'green'
      : 'amber';

  const markerColor = (() => {
    const color = data.markerLabel.toLowerCase();

    if (color.includes('red')) return '#EF4444';
    if (color.includes('yellow')) return '#EAB308';
    if (color.includes('green')) return '#22C55E';
    if (color.includes('blue')) return '#3B82F6';

    return '#94A3B8';
  })();

  return (
    <Card
      title={data.title}
      headerRight={
        <Badge
          label={data.badge}
          variant={headerVariant}
        />
      }
      className="dock-search-card"
    >
      <div className="dock-search-target">
        <div className="dock-target-left">
          <div
            className="blue-marker-box"
            style={{ backgroundColor: markerColor }}
            aria-hidden="true"
          />

          <div className="dock-target-meta">
            <div className="dock-target-title-row">
              <span className="dock-target-name">
                {data.dockId}
              </span>

              <Badge
                label={data.statusBadge}
                variant={statusVariant}
              />
            </div>

            <span className="dock-target-sub">
              {data.markerLabel}
            </span>
          </div>
        </div>
      </div>

      <div className="dock-confidence-block">
        <div className="progress-header-row">
          <span className="progress-label">
            {data.confidenceLabel}
          </span>

          <span className="progress-value progress-value--green">
            {data.confidencePercent}%
          </span>
        </div>

        <ProgressBar
          percent={data.confidencePercent}
          tone="soft-blue"
          ariaLabel={`${data.confidenceLabel}: ${data.confidencePercent}%`}
        />
      </div>

      <span className="card-footnote">
        {data.footnote}
      </span>
    </Card>
  );
}
