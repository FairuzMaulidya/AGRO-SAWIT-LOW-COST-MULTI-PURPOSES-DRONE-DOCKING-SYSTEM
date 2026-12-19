
import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';
import { Card } from './Card';

interface LoRaCommunicationCardProps {
  data: DashboardData['lora'];
}

function WirelessHeaderIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M2.5 6.2C5.6 3.5 10.4 3.5 13.5 6.2"
        stroke="#6EA3F8"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M4.8 8.7C6.6 7.1 9.4 7.1 11.2 8.7"
        stroke="#6EA3F8"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <circle cx="8" cy="11.5" r="1.25" fill="#6EA3F8" />
    </svg>
  );
}

function LoraAntennaIcon() {
  return (
    <svg width="34" height="30" viewBox="0 0 34 30" fill="none" aria-hidden="true">
      <path
        d="M7.5 6.5C4.2 9.8 4.2 15.2 7.5 18.5"
        stroke="#A9C4F8"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M26.5 6.5C29.8 9.8 29.8 15.2 26.5 18.5"
        stroke="#A9C4F8"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M11 9.2C9.1 11.1 9.1 14.1 11 16"
        stroke="#6EA3F8"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M23 9.2C24.9 11.1 24.9 14.1 23 16"
        stroke="#6EA3F8"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <circle cx="17" cy="12.5" r="2.2" fill="#6EA3F8" />
      <path
        d="M17 15V26M13.5 26H20.5"
        stroke="#6EA3F8"
        strokeWidth="1.7"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function LoRaCommunicationCard({
  data,
}: LoRaCommunicationCardProps) {
  const headerVariant =
    data.statusBadge === 'CONNECTED'
      ? 'lora-available'
      : 'amber';

  return (
    <Card
      title={data.title}
      variant="lora"
      headerLeftIcon={<WirelessHeaderIcon />}
      headerRight={
        <Badge
          label={data.statusBadge}
          variant={headerVariant}
        />
      }
      className="lora-card"
    >
      <div className="lora-body">
        <div className="lora-left">
          <LoraAntennaIcon />

          <span className="lora-count">
            {data.totalCountLabel}
          </span>

          <span className="lora-caption">
            {data.totalCaption}
          </span>
        </div>

        <div className="lora-divider" aria-hidden="true" />

        <div className="lora-right">
          {data.docks.length > 0 ? (
            data.docks.map((dock) => {
              const badgeVariant =
                dock.status === 'FULL'
                  ? 'lora-full'
                  : dock.status === 'AVAILABLE'
                    ? 'lora-available'
                    : dock.status === 'LOCAL'
                      ? 'blue'
                      : 'amber';

              return (
                <div key={dock.id} className="lora-dock-row">
                  <div className="lora-dock-left">
                    <span
                      className="lora-green-dot"
                      aria-hidden="true"
                    />

                    <span className="lora-dock-name">
                      {dock.id}
                    </span>
                  </div>

                  <Badge
                    label={dock.status}
                    variant={badgeVariant}
                  />
                </div>
              );
            })
          ) : (
            <span className="card-footnote">
              No LoRa telemetry available.
            </span>
          )}
        </div>
      </div>
    </Card>
  );
}
