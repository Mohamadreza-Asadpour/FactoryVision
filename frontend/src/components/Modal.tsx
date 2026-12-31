import { useEffect, type ReactNode } from 'react';
import { X } from 'lucide-react';

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  width?: string;
}

export function Modal({ open, onClose, title, children, footer, width = 'max-w-2xl' }: ModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70"
      role="dialog"
      aria-modal="true"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className={`bg-panel border border-edge rounded-md w-full ${width} max-h-[90vh] flex flex-col shadow-2xl`}
      >
        <header className="flex items-center justify-between px-4 py-3 border-b border-edge shrink-0">
          <h2 className="text-sm font-semibold text-ink truncate">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-mute hover:text-ink transition-colors"
            aria-label="Close dialog"
          >
            <X size={16} />
          </button>
        </header>
        <div className="flex-1 min-h-0 overflow-y-auto p-4">{children}</div>
        {footer !== undefined && (
          <footer className="flex items-center justify-end gap-2 px-4 py-3 border-t border-edge shrink-0">
            {footer}
          </footer>
        )}
      </div>
    </div>
  );
}

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  message: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  danger = false,
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps): JSX.Element | null {
  if (!open) return null;
  return (
    <Modal open={open} onClose={onCancel} title={title} width="max-w-md">
      <div className="text-sm text-dim leading-relaxed">{message}</div>
      <div className="flex justify-end gap-2 mt-5">
        <button
          type="button"
          onClick={onCancel}
          disabled={busy}
          className="px-3 py-1.5 text-xs font-medium border border-edge rounded text-dim hover:text-ink hover:border-mute transition-colors disabled:opacity-50"
        >
          {cancelLabel}
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={busy}
          className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors disabled:opacity-50 ${
            danger
              ? 'bg-fail text-navy hover:bg-fail/85'
              : 'bg-accent text-navy hover:bg-accent/85'
          }`}
        >
          {confirmLabel}
        </button>
      </div>
    </Modal>
  );
}
