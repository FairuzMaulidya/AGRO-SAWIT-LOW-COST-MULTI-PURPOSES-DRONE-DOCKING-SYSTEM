import { useEffect, useState } from 'react';
import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';

interface PageHeaderProps {
  data: DashboardData['header'];
}

function getJakartaDateLabel(): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Jakarta',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
    .format(new Date())
    .toUpperCase();
}

export function PageHeader({ data }: PageHeaderProps) {
  const [dateLabel, setDateLabel] = useState(
    getJakartaDateLabel
  );

  useEffect(() => {
    const updateDate = () => {
      setDateLabel(getJakartaDateLabel());
    };

    updateDate();

    const intervalId = window.setInterval(
      updateDate,
      60_000
    );

    return () => {
      window.clearInterval(intervalId);
    };
  }, []);

  return (
    <header className="page-header">
      <div>
        <h1 className="page-title">
          {data.title}
        </h1>

        <p className="page-description">
          {data.description}
        </p>
      </div>

      <div className="header-meta">
        <Badge
          label={data.badgeLabel}
          variant="green"
          showDot
        />

        <span className="header-date">
          {dateLabel}
        </span>
      </div>
    </header>
  );
}
