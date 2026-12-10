import { AlertTriangle } from "lucide-react";
import "./AddContactModal.css";

export default function ConfirmDeleteModal({ contact, onCancel, onConfirm, deleting, error }) {
  if (!contact) return null;

  return (
    <div className="modal-overlay" onClick={deleting ? undefined : onCancel}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="confirm-icon">
          <AlertTriangle size={24} />
        </div>
        <h2 className="confirm-title">Delete contact?</h2>
        <p className="confirm-text">
          <strong>{contact.name}</strong> ({contact.phone}) will be permanently removed.
          This cannot be undone.
        </p>

        {error && <div className="alert alert-error">{error}</div>}

        <div className="modal-actions">
          <button className="btn btn-outline" onClick={onCancel} disabled={deleting}>
            Cancel
          </button>
          <button className="btn btn-danger" onClick={onConfirm} disabled={deleting}>
            {deleting ? "Deleting..." : "Delete"}
          </button>
        </div>
      </div>
    </div>
  );
}