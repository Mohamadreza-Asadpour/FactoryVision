import type { LucideIcon } from 'lucide-react';

interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  message?: string;
  action?: React.ReactNode;
}

export function EmptyState({ icon: Icon, title, message, action }: EmptyStateProps): JSX.Element {
  return (
    <div className="flex flex-col items-center justify-center text-center py-10 px-4 gap-2">
      {Icon !== undefined && (
        <Icon size={28} className="text-mute" strokeWidth={1.5} aria-hidden />
      )}
      <div className="text-sm font-medium text-dim">{title}</div>
      {message !== undefined && <div className="text-xs text-mute max-w-sm">{message}</div>}
      {action !== undefined && <div className="mt-2">{action}</div>}
    </div>
  );
}
