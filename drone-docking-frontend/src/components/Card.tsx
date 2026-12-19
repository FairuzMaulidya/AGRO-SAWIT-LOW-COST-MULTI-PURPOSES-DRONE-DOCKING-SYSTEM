import type { ReactNode } from 'react';

interface CardProps {
  title: string;
  headerRight?: ReactNode;
  headerLeftIcon?: ReactNode;
  variant?: 'default' | 'lora';
  className?: string;
  children: ReactNode;
}

/**
 * Shared dashboard card container with optional header icon and right badge slot.
 */
export function Card({
  title,
  headerRight,
  headerLeftIcon,
  variant = 'default',
  className = '',
  children,
}: CardProps) {
  const isLora = variant === 'lora';
  const cardClasses = ['card', isLora ? 'card--lora' : '', className].filter(Boolean).join(' ');
  const titleClasses = ['card-title', isLora ? 'card-title--lora' : ''].filter(Boolean).join(' ');

  return (
    <section className={cardClasses}>
      <div className="card-header">
        <div className="card-header-left">
          {headerLeftIcon}
          <h2 className={titleClasses}>{title}</h2>
        </div>
        {headerRight}
      </div>
      {children}
    </section>
  );
}
