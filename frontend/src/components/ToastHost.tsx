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
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

export type ToastVariant = 'info' | 'success' | 'warning' | 'error';

export interface ToastInput {
  title: string;
  description?: string;
  variant?: ToastVariant;
  durationMs?: number;
}

export interface ToastMessage extends Required<Pick<ToastInput, 'title' | 'variant'>> {
  id: string;
  description?: string;
  durationMs: number;
}

interface ToastContextValue {
  toasts: ToastMessage[];
  showToast: (input: ToastInput) => string;
  dismissToast: (id: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const counterRef = useRef(0);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback((input: ToastInput): string => {
    counterRef.current += 1;
    const id = `toast-${Date.now()}-${counterRef.current}`;
    const next: ToastMessage = {
      id,
      title: input.title,
      description: input.description,
      variant: input.variant ?? 'info',
      durationMs: input.durationMs ?? 5500,
    };
    setToasts((prev) => [...prev.slice(-4), next]);
    return id;
  }, []);

  const value = useMemo(
    () => ({ toasts, showToast, dismissToast }),
    [toasts, showToast, dismissToast],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <ToastHost />
    </ToastContext.Provider>
  );
}

export function useToast(): Pick<ToastContextValue, 'showToast' | 'dismissToast'> {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast deve ser utilizado dentro de <ToastProvider>.');
  }
  return { showToast: ctx.showToast, dismissToast: ctx.dismissToast };
}

function ToastCard({
  toast,
  onDismiss,
}: {
  toast: ToastMessage;
  onDismiss: (id: string) => void;
}) {
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (toast.durationMs <= 0 || paused) return;
    const timer = window.setTimeout(() => {
      onDismiss(toast.id);
    }, toast.durationMs);
    return () => {
      window.clearTimeout(timer);
    };
  }, [toast.id, toast.durationMs, paused, onDismiss]);

  const Icon =
    toast.variant === 'success'
      ? CheckCircle2
      : toast.variant === 'warning'
        ? AlertTriangle
        : toast.variant === 'error'
          ? AlertCircle
          : Info;

  return (
    <div
      className={`toast-item toast-item--${toast.variant}`}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <span className={`toast-icon toast-icon--${toast.variant}`} aria-hidden="true">
        <Icon size={18} />
      </span>
      <div className="toast-body">
        <p className="toast-title">{toast.title}</p>
        {toast.description ? <p className="toast-description">{toast.description}</p> : null}
      </div>
      <button
        type="button"
        className="btn btn-ghost btn-sm"
        onClick={() => onDismiss(toast.id)}
        aria-label={`Fechar notificação: ${toast.title}`}
      >
        <X size={16} aria-hidden="true" />
      </button>
    </div>
  );
}

export function ToastHost() {
  const ctx = useContext(ToastContext);
  const toasts = ctx?.toasts ?? [];
  const dismissToast = ctx?.dismissToast ?? (() => {});

  return (
    <div
      className="toast-host"
      role="region"
      aria-label="Notificações do sistema"
      aria-live="polite"
      aria-relevant="additions text"
    >
      {toasts.map((toast) => (
        <ToastCard key={toast.id} toast={toast} onDismiss={dismissToast} />
      ))}
    </div>
  );
}
