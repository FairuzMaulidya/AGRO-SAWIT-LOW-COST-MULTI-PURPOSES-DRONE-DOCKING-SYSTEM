import type { ReactNode } from 'react';

export type BadgeVariant = 'green' | 'blue' | 'amber' | 'lora-available' | 'lora-full';

interface BadgeProps {
  label: string;
  variant: BadgeVariant;
  showDot?: boolean;
  icon?: ReactNode;
}

/**
 * Reusable status and category pill badge mapped uniformly across variants.
 */
export function Badge({ label, variant, showDot = false, icon }: BadgeProps) {
  return (
    <span className={`badge badge--${variant}`}>
      {showDot && <span className="badge-dot" aria-hidden="true" />}
      {icon}
      <span>{label}</span>
    </span>
  );
}
