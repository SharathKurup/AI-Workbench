interface DeleteConfirmProps {
  title: string;
  message: string;
  error?: string | null;
  onCancel: () => void;
  onConfirm: () => void;
}

/** Asks before something is deleted for good. */
export default function DeleteConfirm({ title, message, error, onCancel, onConfirm }: DeleteConfirmProps) {
  return (
    <div className="delete-confirm-card" role="dialog" aria-label={title}>
      <h3>{title}</h3>
      <p>{message}</p>
      {error && <p className="delete-confirm-error" role="alert">{error}</p>}
      <div className="delete-confirm-actions">
        <button className="session-menu-item" onClick={onCancel}>Cancel</button>
        <button className="session-menu-item danger" onClick={onConfirm}>Delete</button>
      </div>
    </div>
  );
}
