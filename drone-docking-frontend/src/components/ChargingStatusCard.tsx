import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';
import { Card } from './Card';
import { ProgressBar } from './ProgressBar';

interface ChargingStatusCardProps {
  data: DashboardData['charging'];
}

/**
 * Static dummy charging status and progress card (550x138px).
 */
export function ChargingStatusCard({ data }: ChargingStatusCardProps) {
  return (
    <Card
      title={data.title}
      headerRight={<Badge label={data.badge} variant="amber" />}
      className="charging-card"
    >
      <div className="charging-value-row">
        <span className="charging-percent">{data.batteryPercent}%</span>
        <span className="charging-status-text">{data.statusLabel}</span>
      </div>

      <ProgressBar
        percent={data.batteryPercent}
        tone="soft-blue"
        ariaLabel={`Battery level: ${data.batteryPercent}%`}
      />

      <div className="charging-meta-row">
        <span>{data.durationText}</span>
        <span>{data.batteryBeforeText}</span>
      </div>
    </Card>
  );
}
