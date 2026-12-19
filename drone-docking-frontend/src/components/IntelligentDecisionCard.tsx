
import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';
import { Card } from './Card';

interface IntelligentDecisionCardProps {
  data: DashboardData['decision'];
}

export function IntelligentDecisionCard({
  data,
}: IntelligentDecisionCardProps) {
  const statusVariant =
    data.statusBadge === 'RETURN TO DOCK'
      ? 'amber'
      : data.statusBadge === 'WAITING FOR DATA'
        ? 'blue'
        : 'green';

  return (
    <Card
      title={data.title}
      headerRight={
        <Badge
          label={data.badge}
          variant="amber"
        />
      }
      className="decision-card"
    >
      <div className="decision-status-block">
        <Badge
          label={data.statusBadge}
          variant={statusVariant}
        />

        <p className="decision-headline">
          {data.headline}
        </p>

        <p className="decision-desc">
          {data.description}
        </p>
      </div>

      <div className="decision-rules-block">
        <span className="decision-rules-label">
          {data.rulesLabel}
        </span>

        <div className="decision-rule-list">
          {data.rules.map((rule) => (
            <div
              key={rule.metric}
              className="decision-rule-row"
            >
              <span className="decision-rule-metric">
                {rule.metric}
              </span>

              <span className="decision-rule-action">
                {rule.condition} → {rule.action}
              </span>
            </div>
          ))}
        </div>
      </div>

      <span className="decision-footnote">
        {data.disclaimer}
      </span>
    </Card>
  );
}
