import type { DashboardData } from '../data/dashboardData';
import { Badge } from './Badge';
import { Card } from './Card';

type LatestInspectionData = DashboardData['inspection'] & {
  imageUrl?: string | null;
};

interface LatestInspectionCardProps {
  data: LatestInspectionData;
  onOpenInspectionPage?: () => void;
}

/**
 * Compact latest-inspection summary for the Overview page.
 * The image is constrained to a fixed preview area so it cannot push
 * the inspection metadata outside the card.
 */
export function LatestInspectionCard({
  data,
  onOpenInspectionPage,
}: LatestInspectionCardProps) {
  return (
    <>
      <style>{`
        .overview-latest-card {
          width: 100%;
          min-width: 0;
        }

        .overview-latest-card .overview-latest-body {
          display: grid;
          grid-template-columns: minmax(150px, 220px) minmax(0, 1fr);
          align-items: center;
          gap: 16px;
          width: 100%;
          min-width: 0;
        }

        .overview-latest-card .overview-latest-image-wrap {
          width: 100%;
          height: 132px;
          min-width: 0;
          overflow: hidden;
          border-radius: 10px;
          background: #eef2f0;
        }

        .overview-latest-card .overview-latest-image {
          display: block;
          width: 100%;
          height: 100%;
          object-fit: cover;
        }

        .overview-latest-card .overview-latest-placeholder {
          display: flex;
          width: 100%;
          height: 100%;
          align-items: center;
          justify-content: center;
          color: #7b8794;
          font-size: 12px;
        }

        .overview-latest-card .overview-latest-content {
          display: flex;
          flex-direction: column;
          gap: 8px;
          min-width: 0;
        }

        .overview-latest-card .overview-latest-id {
          overflow-wrap: anywhere;
          color: #25364b;
          font-size: 12px;
          font-weight: 650;
        }

        .overview-latest-card .overview-latest-meta,
        .overview-latest-card .overview-latest-caption {
          color: #718096;
          font-size: 11px;
          line-height: 1.45;
        }

        .overview-latest-card .overview-latest-results {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          min-width: 0;
        }

        .overview-latest-card .overview-latest-result {
          display: inline-flex;
          max-width: 100%;
          padding: 6px 9px;
          border: 1px solid #e5eaf0;
          border-radius: 7px;
          background: #f8fafc;
          color: #425466;
          font-size: 11px;
          line-height: 1.4;
          overflow-wrap: anywhere;
        }

        .overview-latest-card .overview-latest-result--green {
          border-color: #d7eee1;
          background: #f0faf4;
          color: #24734b;
        }

        @media (max-width: 900px) {
          .overview-latest-card .overview-latest-body {
            grid-template-columns: minmax(120px, 180px) minmax(0, 1fr);
            gap: 12px;
          }

          .overview-latest-card .overview-latest-image-wrap {
            height: 116px;
          }
        }

        @media (max-width: 600px) {
          .overview-latest-card .overview-latest-body {
            grid-template-columns: minmax(0, 1fr);
          }

          .overview-latest-card .overview-latest-image-wrap {
            height: 180px;
          }
        }
      `}</style>

      <div
        className="inspection-card-link overview-latest-card"
        onClick={onOpenInspectionPage}
        onKeyDown={
          onOpenInspectionPage
            ? (event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onOpenInspectionPage();
                }
              }
            : undefined
        }
        role={onOpenInspectionPage ? 'button' : undefined}
        tabIndex={onOpenInspectionPage ? 0 : undefined}
        aria-label={onOpenInspectionPage ? 'Open Hasil Inspeksi' : undefined}
      >
        <Card
          title={data.title}
          headerRight={<Badge label={data.badge} variant="blue" />}
          className="inspection-card"
        >
          <div className="overview-latest-body">
            <div className="overview-latest-image-wrap">
              {data.imageUrl ? (
                <img
                  className="overview-latest-image"
                  src={data.imageUrl}
                  alt={`Foto inspeksi ${data.inspectionId}`}
                  loading="lazy"
                  onError={(event) => {
                    event.currentTarget.style.display = 'none';
                  }}
                />
              ) : (
                <div className="overview-latest-placeholder">
                  Foto inspeksi belum tersedia
                </div>
              )}
            </div>

            <div className="overview-latest-content">
              <span className="overview-latest-id">
                {data.inspectionId}
              </span>
              <span className="overview-latest-meta">{data.metadata}</span>
              <span className="overview-latest-caption">
                {data.mediaCaption}
              </span>

              <div className="overview-latest-results">
                {data.results.map((line, index) => (
                  <span
                    key={`${index}-${line}`}
                    className={
                      index === 1
                        ? 'overview-latest-result overview-latest-result--green'
                        : 'overview-latest-result'
                    }
                  >
                    {line}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </Card>
      </div>
    </>
  );
}
