import type { ReactNode } from 'react';

/** Base panel with subtle header label (industrial SCADA look). */
interface PanelProps {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = '',
  bodyClassName = 'p-4',
}: PanelProps): JSX.Element {
  return (
    <section
      className={`bg-panel border border-edge rounded-md flex flex-col min-w-0 ${className}`}
    >
      {(title !== undefined || actions !== undefined) && (
        <header className="flex items-center justify-between gap-3 px-4 py-2.5 border-b border-edge shrink-0">
          <div className="min-w-0">
            {title !== undefined && (
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-dim truncate">
                {title}
              </h2>
            )}
            {subtitle !== undefined && (
              <div className="text-xs text-mute mt-0.5 truncate">{subtitle}</div>
            )}
          </div>
          {actions !== undefined && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </header>
      )}
      <div className={`flex-1 min-w-0 ${bodyClassName}`}>{children}</div>
    </section>
  );
}

/** Panel wrapper tuned for charts (fixed-height body). */
interface ChartCardProps {
  title: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  height?: number;
  className?: string;
}

export function ChartCard({
  title,
  actions,
  children,
  height = 260,
  className = '',
}: ChartCardProps): JSX.Element {
  return (
    <Panel title={title} actions={actions} bodyClassName="p-4" className={className}>
      <div style={{ height }} className="w-full">
        {children}
      </div>
    </Panel>
  );
}
