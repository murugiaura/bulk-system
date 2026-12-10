import { useState } from "react";
import * as XLSX from "xlsx";
import { X, Upload, FileSpreadsheet } from "lucide-react";
import { importContacts } from "../../services/contactsApi";
import "./AddContactModal.css";
import "./ImportContactsModal.css";

const MAX_FILE_SIZE = 5 * 1024 * 1024; // 5 MB
const MAX_ROWS = 10000;
const ALLOWED_EXTENSIONS = ["csv", "xlsx", "xls"];

// Returns the index (as a string) of the first heading that matches the pattern
function guessColumn(headers, pattern) {
  const index = headers.findIndex((h) => pattern.test(h));
  return index === -1 ? "" : String(index);
}

export default function ImportContactsModal({ isOpen, onClose, onImported }) {
  const [stage, setStage] = useState("upload"); // upload → map → result
  const [fileName, setFileName] = useState("");
  const [headers, setHeaders] = useState([]);
  const [rows, setRows] = useState([]);
  const [nameCol, setNameCol] = useState("");
  const [phoneCol, setPhoneCol] = useState("");
  const [error, setError] = useState("");
  const [importing, setImporting] = useState(false);
  const [result, setResult] = useState(null);

  if (!isOpen) return null;

  const resetAndClose = () => {
    setStage("upload");
    setFileName("");
    setHeaders([]);
    setRows([]);
    setNameCol("");
    setPhoneCol("");
    setError("");
    setResult(null);
    onClose();
  };

  // ---------- Stage 1: read the file ----------
  const handleFileChange = async (e) => {
    const file = e.target.files[0];
    e.target.value = ""; // lets the user pick the same file again
    if (!file) return;
    setError("");

    const extension = file.name.split(".").pop().toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError("Please choose a CSV or Excel file (.csv, .xlsx or .xls).");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setError("This file is too large. The maximum size is 5 MB.");
      return;
    }

    try {
      const data = await file.arrayBuffer();
      const workbook = XLSX.read(data);
      const sheet = workbook.Sheets[workbook.SheetNames[0]];
      // header: 1 → each row is an array; raw: false → values come as text
      const table = XLSX.utils.sheet_to_json(sheet, { header: 1, raw: false, defval: "" });

      const [headerRow = [], ...dataRows] = table;
      const cleanHeaders = headerRow.map((h, i) => String(h).trim() || `Column ${i + 1}`);
      const nonEmptyRows = dataRows
        .map((cells, i) => ({ cells, rowNumber: i + 2 }))
        .filter(({ cells }) => cells.some((cell) => String(cell).trim() !== ""));

      if (nonEmptyRows.length === 0) {
        setError("The file has no contacts below the heading row.");
        return;
      }
      if (nonEmptyRows.length > MAX_ROWS) {
        setError(`This file has ${nonEmptyRows.length} rows. The maximum is ${MAX_ROWS} per import.`);
        return;
      }

      setFileName(file.name);
      setHeaders(cleanHeaders);
      setRows(nonEmptyRows);
      setNameCol(guessColumn(cleanHeaders, /name/i));
      setPhoneCol(guessColumn(cleanHeaders, /phone|mobile|tel|number/i));
      setStage("map");
    } catch {
      setError("We couldn't read this file. Make sure it's a valid CSV or Excel file.");
    }
  };

  // ---------- Stage 2: map columns and import ----------
  const mappedRows = rows.map(({ cells, rowNumber }) => ({
    row: rowNumber,
    name: String(cells[nameCol] ?? "").trim(),
    phone: String(cells[phoneCol] ?? "").trim(),
  }));

  const handleImport = async () => {
    if (nameCol === "" || phoneCol === "") {
      setError("Please choose which column has the name and which has the phone number.");
      return;
    }
    if (nameCol === phoneCol) {
      setError("Name and phone number must come from different columns.");
      return;
    }

    setError("");
    setImporting(true);
    try {
      const report = await importContacts(mappedRows);
      setResult(report);
      setStage("result");
      onImported(report);
    } catch (err) {
      setError(err.message);
    } finally {
      setImporting(false);
    }
  };

  const problems = result
    ? [...result.invalid, ...result.duplicates].sort((a, b) => a.row - b.row)
    : [];

  return (
    <div className="modal-overlay" onClick={resetAndClose}>
      <div className="modal modal-wide" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Import Contacts</h2>
          <button className="icon-btn" onClick={resetAndClose} title="Close">
            <X size={18} />
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {/* ---------- Upload ---------- */}
        {stage === "upload" && (
          <label className="dropzone">
            <Upload size={28} />
            <span className="dropzone-title">Choose a CSV or Excel file</span>
            <span className="dropzone-hint">
              The first row must contain column headings. Maximum size 5 MB.
            </span>
            <input type="file" accept=".csv,.xlsx,.xls" onChange={handleFileChange} hidden />
          </label>
        )}

        {/* ---------- Column mapping + preview ---------- */}
        {stage === "map" && (
          <>
            <p className="file-info">
              <FileSpreadsheet size={18} />
              {fileName} · {rows.length} rows found
            </p>

            <div className="mapping-grid">
              <div className="form-group">
                <label htmlFor="nameCol">Name column</label>
                <select id="nameCol" value={nameCol} onChange={(e) => setNameCol(e.target.value)}>
                  <option value="">Choose a column…</option>
                  {headers.map((h, i) => (
                    <option key={i} value={String(i)}>{h}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="phoneCol">Phone number column</label>
                <select id="phoneCol" value={phoneCol} onChange={(e) => setPhoneCol(e.target.value)}>
                  <option value="">Choose a column…</option>
                  {headers.map((h, i) => (
                    <option key={i} value={String(i)}>{h}</option>
                  ))}
                </select>
              </div>
            </div>

            <p className="preview-label">Preview (first 5 rows)</p>
            <div className="table-wrapper">
              <table className="preview-table">
                <thead>
                  <tr><th>Row</th><th>Name</th><th>Phone</th></tr>
                </thead>
                <tbody>
                  {mappedRows.slice(0, 5).map((r) => (
                    <tr key={r.row}>
                      <td>{r.row}</td>
                      <td>{r.name || "—"}</td>
                      <td>{r.phone || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="modal-actions">
              <button className="btn btn-outline" onClick={() => setStage("upload")}>
                Back
              </button>
              <button className="btn btn-primary" onClick={handleImport} disabled={importing}>
                {importing ? "Importing..." : `Import ${rows.length} contacts`}
              </button>
            </div>
          </>
        )}

        {/* ---------- Result report ---------- */}
        {stage === "result" && result && (
          <>
            <div className="result-stats">
              <div className="stat success">
                <span className="stat-value">{result.imported}</span>
                <span className="stat-label">Imported</span>
              </div>
              <div className="stat warning">
                <span className="stat-value">{result.duplicates.length}</span>
                <span className="stat-label">Duplicates skipped</span>
              </div>
              <div className="stat danger">
                <span className="stat-value">{result.invalid.length}</span>
                <span className="stat-label">Invalid rows</span>
              </div>
            </div>

            {problems.length > 0 && (
              <>
                <p className="preview-label">Rows that were not imported</p>
                <div className="table-wrapper problems-wrapper">
                  <table className="preview-table">
                    <thead>
                      <tr><th>Row</th><th>Name</th><th>Phone</th><th>Reason</th></tr>
                    </thead>
                    <tbody>
                      {problems.map((p) => (
                        <tr key={`${p.row}-${p.reason}`}>
                          <td>{p.row}</td>
                          <td>{p.name || "—"}</td>
                          <td>{p.phone || "—"}</td>
                          <td>{p.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            <div className="modal-actions">
              <button className="btn btn-primary" onClick={resetAndClose}>Done</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}