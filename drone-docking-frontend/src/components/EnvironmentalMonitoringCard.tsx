import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';
import { Card } from './Card';

interface EnvironmentalMonitoringCardProps {
  data: DashboardData['environmental'];
}

export function EnvironmentalMonitoringCard({
  data,
}: EnvironmentalMonitoringCardProps) {
  const badgeVariant: 'green' | 'blue' | 'amber' =
    data.badge === 'API DATA'
      ? 'green'
      : data.badge === 'DEMO DATA'
        ? 'amber'
        : 'blue';

  return (
    <Card
      title={data.title}
      headerRight={
        <Badge
          label={data.badge}
          variant={badgeVariant}
          showDot
        />
      }
      className="env-card"
    >
      <div className="env-readings">
        {data.readings.map((reading) => (
          <div
            key={reading.label}
            className="env-reading-item"
          >
            <span className="env-reading-value">
              {reading.value}
            </span>

            <span className="env-reading-label">
              {reading.label}
            </span>
          </div>
        ))}
      </div>

      <div className="env-trend-section">
        <span className="env-trend-title">
          {data.trendTitle}
        </span>

        <div
          className="env-bar-chart"
          aria-label={data.trendTitle}
        >
          {data.hourlyBars.map((bar, index) => (
            <div
              key={`${bar.hour}-${index}`}
              className="env-bar-col"
            >
              <div
                className={`env-bar ${
                  bar.isCurrent ? 'env-bar--active' : ''
                }`}
                style={{
                  height: `${bar.visualHeightPx}px`,
                }}
                aria-hidden="true"
              />

              <span className="env-bar-label">
                {bar.hour}
              </span>
            </div>
          ))}
        </div>
      </div>
    </Card>
  );
}
