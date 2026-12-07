import { useEffect, useId, useRef } from 'react';
import { AlertTriangle, Info, ShieldAlert } from 'lucide-react';

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'default' | 'warning' | 'danger';
  closedBy?: 'closerequest' | 'any' | 'none';
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirmar',
  cancelLabel = 'Cancelar',
  variant = 'default',
  closedBy = 'closerequest',
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const cancelBtnRef = useRef<HTMLButtonElement>(null);
  const onConfirmRef = useRef(onConfirm);
  const onCancelRef = useRef(onCancel);
  const titleId = useId();
  const descId = useId();

  onConfirmRef.current = onConfirm;
  onCancelRef.current = onCancel;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      const choice = dialog.returnValue;
      dialog.returnValue = '';
      if (choice === 'confirm') {
        onConfirmRef.current();
      } else {
        onCancelRef.current();
      }
    };

    dialog.addEventListener('close', handleClose);
    return () => {
      dialog.removeEventListener('close', handleClose);
    };
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.returnValue = '';
      dialog.showModal();
      // Ensure safe Cancel button receives focus on subsequent modal openings
      if (cancelBtnRef.current && document.activeElement !== cancelBtnRef.current) {
        cancelBtnRef.current.focus();
      }
    } else if (!open && dialog.open) {
      dialog.returnValue = '';
      dialog.close();
    }
  }, [open]);

  const Icon =
    variant === 'danger' ? ShieldAlert : variant === 'warning' ? AlertTriangle : Info;

  return (
    <dialog
      ref={dialogRef}
      className="confirm-dialog"
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      {...({ closedby: closedBy } as Record<string, unknown>)}
    >
      <div className="confirm-dialog__content">
        <div className="confirm-dialog__header">
          <span
            className={`confirm-dialog__icon confirm-dialog__icon--${variant}`}
            aria-hidden="true"
          >
            <Icon size={20} />
          </span>
          <div>
            <h1 id={titleId} className="dialog-title">
              {title}
            </h1>
            {description ? (
              <p id={descId} className="dialog-description">
                {description}
              </p>
            ) : null}
          </div>
        </div>

        <form method="dialog" className="dialog-actions">
          <button
            ref={cancelBtnRef}
            type="submit"
            value="cancel"
            className="btn btn-secondary"
            {...({ autofocus: '' } as Record<string, unknown>)}
          >
            {cancelLabel}
          </button>
          <button
            type="submit"
            value="confirm"
            className={`btn ${variant === 'danger' ? 'btn-danger' : 'btn-primary'}`}
          >
            {confirmLabel}
          </button>
        </form>
      </div>
    </dialog>
  );
}
