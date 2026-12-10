import { useNavigate } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import {
  Users,
  UserPlus,
  Upload,
  Search,
  FileSpreadsheet,
  Pencil,
  Trash2,
  CheckCircle,
  ChevronLeft,
  ChevronRight,
  Send,
} from "lucide-react";
import {
  createContact,
  getContacts,
  updateContact,
  deleteContact,
  getContactSummary,
} from "../services/contactsApi";
import AddContactModal from "../components/contacts/AddContactModal";
import ImportContactsModal from "../components/contacts/ImportContactsModal";
import ConfirmDeleteModal from "../components/contacts/ConfirmDeleteModal";
import "../styles/Contacts.css";

const PAGE_SIZE = 20;

// Summary cards are still placeholders. We connect them in Step 8.


export default function Contacts() {
  // Search, filter and pagination
  const navigate = useNavigate();
  const [searchTerm, setSearchTerm] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [page, setPage] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);

  // Data
  const [contacts, setContacts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  // STEP 7: selected contacts, kept across pages and searches
  // A Map of id → contact, e.g. Map { 12 → {id: 12, name: "Jane", ...} }
  const [selected, setSelected] = useState(() => new Map());
  const selectAllRef = useRef(null); // the header checkbox

  // Add / Edit form
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingContact, setEditingContact] = useState(null);

  // Import window
  const [isImportOpen, setIsImportOpen] = useState(false);

  // Delete confirmation
  const [contactToDelete, setContactToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  // Wait until the user stops typing for 400 ms, then search from page 1
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
      setPage(1);
    }, 400);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Fetch the current page whenever the page, search, filter or reloadKey changes
  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      setLoadError("");
      try {
        const data = await getContacts({
          page,
          pageSize: PAGE_SIZE,
          search: debouncedSearch,
          source: sourceFilter,
        });
        if (!cancelled) {
          setContacts(data.contacts);
          setTotalCount(data.count);
        }
      } catch (err) {
        if (!cancelled) setLoadError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [page, debouncedSearch, sourceFilter, reloadKey]);

  const refresh = () => setReloadKey((key) => key + 1);
    // STEP 8: real totals from the database
  const [summary, setSummary] = useState(null); // { total, manual, imported }
  const [summaryError, setSummaryError] = useState(false);

  // Load the totals on page open, and again whenever refresh() is called
  useEffect(() => {
    let cancelled = false;

    getContactSummary()
      .then((data) => {
        if (!cancelled) {
          setSummary(data);
          setSummaryError(false);
        }
      })
      .catch(() => {
        if (!cancelled) setSummaryError(true);
      });

    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  const summaryCards = [
    { label: "Total Contacts", value: summary?.total, icon: Users, variant: "navy" },
    { label: "Manually Added", value: summary?.manual, icon: UserPlus, variant: "green" },
    { label: "Imported", value: summary?.imported, icon: FileSpreadsheet, variant: "blue" },
  ];

  const showSuccess = (message) => {
    setSuccessMessage(message);
    setTimeout(() => setSuccessMessage(""), 4000);
  };

  // ---------- STEP 7: Selection ----------
  const selectedOnPage = contacts.filter((c) => selected.has(c.id)).length;
  const allPageSelected = contacts.length > 0 && selectedOnPage === contacts.length;
  const somePageSelected = selectedOnPage > 0 && !allPageSelected;

  // Show a "–" in the header checkbox when only some rows on the page are ticked
  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = somePageSelected;
    }
  }, [somePageSelected]);

  const toggleContact = (contact) => {
    setSelected((prev) => {
      const next = new Map(prev);
      if (next.has(contact.id)) {
        next.delete(contact.id);
      } else {
        next.set(contact.id, contact);
      }
      return next;
    });
  };

  const togglePage = () => {
    setSelected((prev) => {
      const next = new Map(prev);
      if (allPageSelected) {
        contacts.forEach((c) => next.delete(c.id)); // untick everyone on this page
      } else {
        contacts.forEach((c) => next.set(c.id, c)); // tick everyone on this page
      }
      return next;
    });
  };

  const clearSelection = () => setSelected(new Map());

  // ---------- Add / Edit ----------
  const openAddForm = () => {
    setEditingContact(null);
    setIsFormOpen(true);
  };

  const openEditForm = (contact) => {
    setEditingContact(contact);
    setIsFormOpen(true);
  };

  const closeForm = () => {
    setIsFormOpen(false);
    setEditingContact(null);
  };

  const handleSaveContact = async ({ name, phone }) => {
    if (editingContact) {
      const updated = await updateContact(editingContact.id, { name, phone });
      setContacts((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      // STEP 7: if this contact is selected, keep its new details in the selection
      setSelected((prev) => {
        if (!prev.has(updated.id)) return prev;
        const next = new Map(prev);
        next.set(updated.id, updated);
        return next;
      });
      showSuccess(`${updated.name} was updated successfully.`);
    } else {
      const saved = await createContact({ name, phone });
      showSuccess(`${saved.name} was added successfully.`);
      setPage(1);
      refresh();
    }
  };

  // ---------- Import ----------
  const handleImported = (report) => {
    if (report.imported === 0) return;
    showSuccess(`${report.imported} contacts were imported successfully.`);
    setPage(1);
    refresh();
  };

  // ---------- Delete ----------
  const askToDelete = (contact) => {
    setDeleteError("");
    setContactToDelete(contact);
  };

  const cancelDelete = () => {
    if (!deleting) setContactToDelete(null);
  };

  const confirmDelete = async () => {
    setDeleting(true);
    setDeleteError("");
    try {
      await deleteContact(contactToDelete.id);
      // STEP 7: a deleted contact can't stay selected
      setSelected((prev) => {
        if (!prev.has(contactToDelete.id)) return prev;
        const next = new Map(prev);
        next.delete(contactToDelete.id);
        return next;
      });
            showSuccess(`${contactToDelete.name} was deleted.`);
      setContactToDelete(null);
      if (contacts.length === 1 && page > 1) {
        setPage((p) => p - 1); // go back a page if this one is now empty
      }
      refresh(); // reload the table and the summary cards
    } catch (err) {
      setDeleteError(err.message);
    } finally {
      setDeleting(false);
    }
  };

  // ---------- Values for display ----------
  const otherPhones = contacts
    .filter((c) => c.id !== editingContact?.id)
    .map((c) => c.phone);

  const isFiltering = debouncedSearch !== "" || sourceFilter !== "";
  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
  const firstShown = totalCount === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const lastShown = Math.min(page * PAGE_SIZE, totalCount);
  const firstLoad = loading && contacts.length === 0;
  const selectedElsewhere = selected.size - selectedOnPage; // STEP 7

  return (
    <div className="contacts-page">
      {/* ---------- Header ---------- */}
      <div className="contacts-header">
        <div>
          <h1>Contacts</h1>
          <p className="contacts-subtitle">
            Manage your recipients. Add contacts manually or import them from a file.
          </p>
        </div>

        <div className="contacts-actions">
          <button className="btn btn-outline" onClick={() => setIsImportOpen(true)}>
            <Upload size={18} />
            Import Contacts
          </button>
          <button className="btn btn-primary" onClick={openAddForm}>
            <UserPlus size={18} />
            Add Contact
          </button>
        </div>
      </div>

      {/* ---------- Success message ---------- */}
      {successMessage && (
        <div className="alert alert-success">
          <CheckCircle size={18} />
          {successMessage}
        </div>
      )}

      {/* ---------- Summary cards ---------- */}
      <div className="summary-grid">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="summary-card">
              <div className={`summary-icon ${card.variant}`}>
                <Icon size={22} />
              </div>
              <div>
                <p className="summary-label">{card.label}</p>
                <p className="summary-value" title={summaryError ? "Could not load totals" : undefined}>
  {summaryError ? "—" : summary ? card.value.toLocaleString() : "…"}
</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* ---------- Table container ---------- */}
      <div className="table-card">
        <div className="table-toolbar">
          <div className="search-box">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search by name or phone number..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>

          <select
            className="source-filter"
            aria-label="Filter by source"
            value={sourceFilter}
            onChange={(e) => {
              setSourceFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All sources</option>
            <option value="manual">Manual</option>
            <option value="imported">Imported</option>
          </select>
        </div>

        {/* STEP 7: selection bar */}
        {selected.size > 0 && (
          <div className="selection-bar">
            <span>
              <span className="selection-count">
                {selected.size.toLocaleString()} contact{selected.size === 1 ? "" : "s"} selected
              </span>
              {selectedElsewhere > 0 && (
                <span className="selection-note">
                  ({selectedElsewhere.toLocaleString()} not shown on this page)
                </span>
              )}
            </span>
                       <div className="selection-actions">
              <button className="link-btn" onClick={clearSelection}>
                Clear selection
              </button>
              <button
                className="btn btn-primary btn-sm"
                onClick={() =>
                  navigate("/compose", {
                    state: { recipients: Array.from(selected.values()) },
                  })
                }
              >
                <Send size={16} />
                Message selected
              </button>
            </div>
          </div>
        )}

        <div className={`table-wrapper ${loading && !firstLoad ? "is-refreshing" : ""}`}>
          <table className="contacts-table">
            <thead>
              <tr>
                <th className="checkbox-cell">
                  {/* STEP 7: select / deselect everyone on this page */}
                  <input
                    type="checkbox"
                    ref={selectAllRef}
                    checked={allPageSelected}
                    onChange={togglePage}
                    disabled={contacts.length === 0}
                    aria-label="Select all contacts on this page"
                  />
                </th>
                <th>Name</th>
                <th>Phone Number</th>
                <th>Date Added</th>
                <th>Source</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {firstLoad && (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: 24 }}>
                    Loading contacts...
                  </td>
                </tr>
              )}

              {!loading && loadError && (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: 24, color: "#b42318" }}>
                    {loadError}
                  </td>
                </tr>
              )}

              {!loading && !loadError && contacts.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", padding: 24 }}>
                    {isFiltering
                      ? "No contacts match your search or filter."
                      : 'No contacts yet. Click "Add Contact" or "Import Contacts" to get started.'}
                  </td>
                </tr>
              )}

              {!loadError &&
                contacts.map((contact) => {
                  const isSelected = selected.has(contact.id); // STEP 7
                  return (
                    <tr key={contact.id} className={isSelected ? "is-selected" : ""}>
                      <td className="checkbox-cell">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleContact(contact)}
                          aria-label={`Select ${contact.name}`}
                        />
                      </td>
                      <td className="contact-name">{contact.name}</td>
                      <td>{contact.phone}</td>
                      <td>{contact.dateAdded}</td>
                      <td>
                        <span className={`badge ${contact.source.toLowerCase()}`}>
                          {contact.source}
                        </span>
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-btn"
                            title="Edit"
                            aria-label={`Edit ${contact.name}`}
                            onClick={() => openEditForm(contact)}
                          >
                            <Pencil size={16} />
                          </button>
                          <button
                            className="icon-btn danger"
                            title="Delete"
                            aria-label={`Delete ${contact.name}`}
                            onClick={() => askToDelete(contact)}
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>

        {/* ---------- Pagination ---------- */}
        {totalCount > 0 && !loadError && (
          <div className="pagination">
            <span className="pagination-info">
              Showing {firstShown}–{lastShown} of {totalCount.toLocaleString()} contacts
            </span>
            <div className="pagination-controls">
              <button
                className="btn btn-outline btn-sm"
                onClick={() => setPage((p) => p - 1)}
                disabled={page === 1 || loading}
              >
                <ChevronLeft size={16} />
                Previous
              </button>
              <span className="pagination-page">
                Page {page} of {totalPages}
              </span>
              <button
                className="btn btn-outline btn-sm"
                onClick={() => setPage((p) => p + 1)}
                disabled={page >= totalPages || loading}
              >
                Next
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* ---------- Modals ---------- */}
      <AddContactModal
        isOpen={isFormOpen}
        onClose={closeForm}
        onSave={handleSaveContact}
        existingPhones={otherPhones}
        contact={editingContact}
      />
      <ImportContactsModal
        isOpen={isImportOpen}
        onClose={() => setIsImportOpen(false)}
        onImported={handleImported}
      />
      <ConfirmDeleteModal
        contact={contactToDelete}
        onCancel={cancelDelete}
        onConfirm={confirmDelete}
        deleting={deleting}
        error={deleteError}
      />
    </div>
  );
}