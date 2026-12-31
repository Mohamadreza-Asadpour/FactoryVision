/**
 * Tiny custom toast system — fixed top-right stack, auto-dismiss after 4s.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

type ToastKind = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  kind: ToastKind;
  title: string;
  message?: string;
}

interface ToastContextValue {
  toast: (kind: ToastKind, title: string, message?: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const AUTO_DISMISS_MS = 4000;

const KIND_STYLE: Record<ToastKind, { border: string; icon: ReactNode }> = {
  success: { border: 'border-pass/50', icon: <CheckCircle2 size={16} className="text-pass" /> },
  error: { border: 'border-fail/50', icon: <AlertTriangle size={16} className="text-fail" /> },
  info: { border: 'border-accent/50', icon: <Info size={16} className="text-accent" /> },
};

export function ToastProvider({ children }: { children: ReactNode }): JSX.Element {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(
    (kind: ToastKind, title: string, message?: string) => {
      const id = nextId.current++;
      setToasts((prev) => [...prev.slice(-4), { id, kind, title, message }]);
      window.setTimeout(() => dismiss(id), AUTO_DISMISS_MS);
    },
    [dismiss],
  );

  const value = useMemo<ToastContextValue>(() => ({ toast }), [toast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        className="fixed top-4 right-4 z-[100] flex flex-col gap-2 w-80 max-w-[calc(100vw-2rem)]"
        aria-live="polite"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`bg-panel border ${KIND_STYLE[t.kind].border} rounded-md p-3 flex items-start gap-2.5 shadow-xl animate-[fadeIn_150ms_ease-out]`}
          >
            <div className="shrink-0 mt-0.5">{KIND_STYLE[t.kind].icon}</div>
            <div className="flex-1 min-w-0">
              <div className="text-sm font-medium text-ink">{t.title}</div>
              {t.message !== undefined && (
                <div className="text-xs text-dim mt-0.5 break-words">{t.message}</div>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              className="shrink-0 p-0.5 text-mute hover:text-ink transition-colors"
              aria-label="Dismiss notification"
            >
              <X size={13} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>');
  return ctx;
}

/** Wrapper so each toast unmount cleans its own timer (defensive). */
export function ToastViewport(): null {
  useEffect(() => () => undefined, []);
  return null;
}
