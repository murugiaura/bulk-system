import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { normalizeKenyanPhone } from "../../utils/phone";
import "./AddContactModal.css";

const emptyForm = { name: "", phone: "" };

export default function AddContactModal({
  isOpen,
  onClose,
  onSave,
  existingPhones,
  contact = null, // NEW: pass a contact to edit it; leave empty to add a new one
}) {
  const isEditing = contact !== null;
  const [form, setForm] = useState(emptyForm);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState("");
  const [saving, setSaving] = useState(false);

  // NEW: each time the form opens, fill it with the contact's details (edit)
  // or clear it (add)
  useEffect(() => {
    if (isOpen) {
      setForm(contact ? { name: contact.name, phone: contact.phone } : emptyForm);
      setErrors({});
      setServerError("");
    }
  }, [isOpen, contact]);

  if (!isOpen) return null;

  const handleChange = (e) => {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: value }));
    setErrors((prev) => ({ ...prev, [name]: "" }));
  };

  const validate = () => {
    const newErrors = {};
    const name = form.name.trim();
    const phone = normalizeKenyanPhone(form.phone);

    if (!name) {
      newErrors.name = "Full name is required.";
    } else if (name.length < 2) {
      newErrors.name = "Name must be at least 2 characters.";
    } else if (!/^[\p{L}\s'.-]+$/u.test(name)) {
      newErrors.name = "Name can only contain letters, spaces, apostrophes, dots and hyphens.";
    }

    if (!form.phone.trim()) {
      newErrors.phone = "Phone number is required.";
    } else if (!phone) {
      newErrors.phone = "Enter a valid Kenyan number, e.g. 0712345678 or +254712345678.";
    } else if (existingPhones.includes(phone)) {
      newErrors.phone = "A contact with this phone number already exists.";
    }

    return { newErrors, name, phone };
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError("");

    const { newErrors, name, phone } = validate();
    setErrors(newErrors);
    if (Object.keys(newErrors).length > 0) return;

    setSaving(true);
    try {
      await onSave({ name, phone });
      onClose();
    } catch (err) {
      setServerError(err.message || "Could not save the contact. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>{isEditing ? "Edit Contact" : "Add Contact"}</h2>
          <button className="icon-btn" onClick={onClose} title="Close">
            <X size={18} />
          </button>
        </div>

        {serverError && <div className="alert alert-error">{serverError}</div>}

        <form onSubmit={handleSubmit} noValidate>
          <div className="form-group">
            <label htmlFor="name">Full Name</label>
            <input
              id="name"
              name="name"
              type="text"
              placeholder="e.g. Jane Wanjiku"
              value={form.name}
              onChange={handleChange}
              className={errors.name ? "input-error" : ""}
            />
            {errors.name && <p className="field-error">{errors.name}</p>}
          </div>

          <div className="form-group">
            <label htmlFor="phone">Phone Number</label>
            <input
              id="phone"
              name="phone"
              type="tel"
              placeholder="e.g. 0712345678"
              value={form.phone}
              onChange={handleChange}
              className={errors.phone ? "input-error" : ""}
            />
            {errors.phone && <p className="field-error">{errors.phone}</p>}
          </div>

          <div className="modal-actions">
            <button type="button" className="btn btn-outline" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : isEditing ? "Save Changes" : "Save Contact"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}