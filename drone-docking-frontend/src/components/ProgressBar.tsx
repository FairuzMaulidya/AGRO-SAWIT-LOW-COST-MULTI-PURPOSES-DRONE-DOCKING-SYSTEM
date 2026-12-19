interface ProgressBarProps {
  percent: number;
  tone?: 'blue' | 'green' | 'soft-blue';
  ariaLabel: string;
}

/**
 * Clean horizontal progress bar with clamped percentage width.
 */
export function ProgressBar({ percent, tone = 'soft-blue', ariaLabel }: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(100, percent));

  return (
    <div
      className="progress-track"
      role="progressbar"
      aria-valuenow={clamped}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={ariaLabel}
    >
      <div className={`progress-fill progress-fill--${tone}`} style={{ width: `${clamped}%` }} />
    </div>
  );
}
