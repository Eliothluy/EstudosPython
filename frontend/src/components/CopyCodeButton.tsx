import { useEffect, useRef, useState } from 'react';
import { AlertCircle, Check, Copy } from 'lucide-react';

export interface CopyCodeButtonProps {
  text: string;
  label?: string;
  ariaLabel: string;
  className?: string;
}

function fallbackLegacyCopy(text: string): boolean {
  const previousFocus = document.activeElement as HTMLElement | null;
  const field = document.createElement('textarea');
  field.value = text;
  field.setAttribute('readonly', '');
  field.style.cssText = 'position:fixed;inset-block-start:0;inset-inline-start:-9999px;opacity:0';
  document.body.append(field);
  field.select();
  try {
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    field.remove();
    previousFocus?.focus?.({ preventScroll: true });
  }
}

export function CopyCodeButton({
  text,
  label = 'Copiar',
  ariaLabel,
  className = '',
}: CopyCodeButtonProps) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const [liveMessage, setLiveMessage] = useState('');
  const timerRef = useRef<number | null>(null);
  const lastAnnouncementRef = useRef('');

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  const announce = (baseMessage: string) => {
    // Append NBSP on repeated identical status so screen readers (VoiceOver) still announce it
    const nextMessage =
      lastAnnouncementRef.current === baseMessage ? `${baseMessage}\u00A0` : baseMessage;
    lastAnnouncementRef.current = nextMessage;
    setLiveMessage('');
    window.requestAnimationFrame(() => {
      setLiveMessage(nextMessage);
    });
  };

  const handleCopy = async () => {
    const trimmed = text;
    if (!trimmed) return;

    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }

    let ok = false;
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        await navigator.clipboard.writeText(trimmed);
        ok = true;
      } else {
        ok = fallbackLegacyCopy(trimmed);
      }
    } catch {
      ok = fallbackLegacyCopy(trimmed);
    }

    setState(ok ? 'copied' : 'failed');
    announce(ok ? 'Copiado' : 'Falha ao copiar');

    timerRef.current = window.setTimeout(() => {
      setState('idle');
      setLiveMessage('');
      timerRef.current = null;
    }, 2200);
  };

  const Icon = state === 'copied' ? Check : state === 'failed' ? AlertCircle : Copy;
  const visibleText =
    state === 'copied' ? 'Copiado' : state === 'failed' ? 'Falhou' : label;

  return (
    <span className="copy-control">
      <button
        type="button"
        className={`btn btn-secondary btn-sm copy-button ${className}`.trim()}
        onClick={() => void handleCopy()}
        aria-label={ariaLabel}
        data-copied={state === 'copied' ? '' : undefined}
        data-failed={state === 'failed' ? '' : undefined}
      >
        <Icon size={14} aria-hidden="true" />
        <span>{visibleText}</span>
      </button>
      <span className="copy-status-sr visually-hidden" role="status" aria-live="polite">
        {liveMessage}
      </span>
    </span>
  );
}
