import { useEffect, useState } from "react";
import { Search, X, Users, Info } from "lucide-react";
import { getContacts } from "../../services/contactsApi";

const PAGE_SIZE = 20;
const MAX_CHIPS = 30; // show at most 30 chips, then "+N more"

export default function RecipientSelector({
  selected,       // Map of id → contact
  allSelected,    // true when "all contacts" mode is on
  totalContacts,  // total contacts in the database (or null while loading)
  onToggle,       // (contact) => tick / untick one contact
  onRemove,       // (id) => remove one contact
  onClear,        // () => remove everyone
  onSelectAll,    // (true/false) => turn "all contacts" mode on or off
}) {
  const [searchTerm, setSearchTerm] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [page, setPage] = useState(1);
  const [contacts, setContacts] = useState([]);
  const [matchCount, setMatchCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Wait until the user stops typing, then start again from page 1
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchTerm.trim());
      setPage(1);
    }, 400);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Load a page of contacts. Page 1 replaces the list; later pages are added to it.
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");

    getContacts({ page, pageSize: PAGE_SIZE, search: debouncedSearch })
      .then(({ contacts: results, count }) => {
        if (cancelled) return;
        setContacts((prev) => (page === 1 ? results : [...prev, ...results]));
        setMatchCount(count);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [page, debouncedSearch]);

  const hasMore = contacts.length < matchCount;
  const recipientCount = allSelected ? totalContacts ?? 0 : selected.size;
  const chips = Array.from(selected.values()).slice(0, MAX_CHIPS);
  const hiddenChips = selected.size - chips.length;

  return (
    <section className="compose-card">
      {/* ---------- Header ---------- */}
      <div className="compose-card-header">
        <div className="compose-card-title">
          <Users size={20} />
          <h2>Recipients</h2>
        </div>
        <span className="compose-pill">
          {recipientCount.toLocaleString()} phone number{recipientCount === 1 ? "" : "s"}
        </span>
      </div>

      {/* ---------- Search + select all ---------- */}
      <div className="compose-toolbar">
        <div className={`compose-search ${allSelected ? "is-disabled" : ""}`}>
          <Search size={18} />
          <input
            type="text"
            placeholder="Search contacts by name or phone..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            disabled={allSelected}
          />
        </div>
        <button
          className={`compose-btn-outline ${allSelected ? "is-active" : ""}`}
          onClick={() => onSelectAll(!allSelected)}
          disabled={!totalContacts}
        >
          {allSelected
            ? "Choose individually"
            : `Select all${totalContacts ? ` ${totalContacts.toLocaleString()}` : ""} contacts`}
        </button>
      </div>

      {allSelected && (
        <div className="compose-info">
          <Info size={16} />
          <span>
            All {totalContacts?.toLocaleString()} contacts are selected. Click “Choose
            individually” to pick specific people instead.
          </span>
        </div>
      )}

      {/* ---------- Contact list ---------- */}
      <ul className={`recipient-list ${allSelected ? "is-disabled" : ""}`}>
        {loading && contacts.length === 0 && (
          <li className="recipient-status">Loading contacts...</li>
        )}
        {!loading && error && <li className="recipient-status is-error">{error}</li>}
        {!loading && !error && contacts.length === 0 && (
          <li className="recipient-status">
            {debouncedSearch ? "No contacts match your search." : "No contacts saved yet."}
          </li>
        )}

        {contacts.map((contact) => {
          const isSelected = allSelected || selected.has(contact.id);
          return (
            <li key={contact.id} className={isSelected ? "is-selected" : ""}>
              <label>
                <input
                  type="checkbox"
                  checked={isSelected}
                  disabled={allSelected}
                  onChange={() => onToggle(contact)}
                />
                <span className="recipient-name">{contact.name}</span>
                <span className="recipient-phone">{contact.phone}</span>
              </label>
            </li>
          );
        })}

        {hasMore && !error && (
          <li className="recipient-more">
            <button
              className="compose-link-btn"
              onClick={() => setPage((p) => p + 1)}
              disabled={loading}
            >
              {loading ? "Loading..." : "Load more"}
            </button>
          </li>
        )}
      </ul>
      {matchCount > 0 && (
        <p className="list-footer-text">
          Showing {contacts.length.toLocaleString()} of {matchCount.toLocaleString()} contacts
        </p>
      )}

      {/* ---------- Selected recipients ---------- */}
      <div className="selected-section">
        <div className="selected-header">
          <p className="compose-label">Selected recipients</p>
          {recipientCount > 0 && (
            <button className="compose-link-btn" onClick={onClear}>
              Clear all
            </button>
          )}
        </div>

        <div className="chip-list">
          {allSelected ? (
            <span className="chip chip-all">
              All contacts ({totalContacts?.toLocaleString()})
              <button
                className="chip-remove"
                aria-label="Remove all contacts"
                onClick={() => onSelectAll(false)}
              >
                <X size={14} />
              </button>
            </span>
          ) : selected.size === 0 ? (
            <span className="empty-text">No recipients selected yet.</span>
          ) : (
            <>
              {chips.map((contact) => (
                <span key={contact.id} className="chip" title={contact.phone}>
                  {contact.name}
                  <button
                    className="chip-remove"
                    aria-label={`Remove ${contact.name}`}
                    onClick={() => onRemove(contact.id)}
                  >
                    <X size={14} />
                  </button>
                </span>
              ))}
              {hiddenChips > 0 && (
                <span className="chip-more">+{hiddenChips.toLocaleString()} more</span>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}