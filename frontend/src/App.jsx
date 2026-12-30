import { useEffect, useState } from "react";
import "./App.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8001";

const SAMPLE_MESSAGE =
  "Hi, I need a website for my bakery with a menu and contact page. Should look modern. Need it before the festival.";

const PLACEHOLDER = "To be confirmed";

async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: { "Content-Type": "application/json" }, ...options });
  } catch {
    throw new Error("Could not reach the backend. Make sure the API server is running.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`);
  }
  return res.json();
}

const DELIVERY = { not_started: "Not Started", done: "Delivered" };
const FIELDS = { value: "Value", label: "Status", source_quote: "Client quote", conflict_quote: "Conflicting quote", pending_value: "Pending value", delivery_status: "Delivery" };
const SOURCES = { manual: "manual edit", client_reply: "client reply", migration: "migration" };
const shown = (value) => (value === null ? "(none)" : DELIVERY[value] || String(value));

export default function App() {
  const [message, setMessage] = useState(SAMPLE_MESSAGE);
  const [brief, setBrief] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [activeQuote, setActiveQuote] = useState("");
  const [replyText, setReplyText] = useState("");
  const [copied, setCopied] = useState(false);
  const [history, setHistory] = useState([]);
  const [versions, setVersions] = useState([]);


  // Inline edit state
  const [editingId, setEditingId] = useState(null);
  const [editValue, setEditValue] = useState("");
  const [newItem, setNewItem] = useState({ category: "definition_of_done", value: "" });
async function fetchHistory() {
  try {
    const res = await fetch(`${API_BASE}/briefs`);
    if (res.ok) setHistory(await res.json());
  } catch {
    // ignore if backend isn't up yet
  }
}

async function fetchVersions(briefId) {
  try {
    const res = await fetch(`${API_BASE}/briefs/${briefId}/versions`);
    if (res.ok) setVersions(await res.json());
  } catch {
    setVersions([]);
  }
}

async function loadBriefById(briefId) {
  setError("");
  setActiveQuote("");
  setEditingId(null);
  setReplyText("");
  try {
    const res = await fetch(`${API_BASE}/briefs/${briefId}`);
    if (!res.ok) throw new Error();
    const data = await res.json();
    setBrief(data);
    setMessage(data.original_text);
    fetchVersions(data.id);
  } catch {
    setError("Could not load that brief.");
  }
}

useEffect(() => {
  fetchHistory();
}, []);

  async function handleAnalyze(e) {
    e.preventDefault();
    setError("");
    if (!message.trim()) {
      setError("Please paste a client message first.");
      return;
    }
    setLoading(true);
    setActiveQuote("");
    setEditingId(null);
    setReplyText("");
    try {
      const data = await api("/briefs", { method: "POST", body: JSON.stringify({ original_text: message }) });
      setBrief(data);
      fetchVersions(data.id);
      fetchHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function startEdit(item) {
    setEditingId(item.id);
    setEditValue(item.value === PLACEHOLDER ? "" : item.value);
  }

  // Every change goes through the server, which decides the status.
  async function change(path, method, body) {
    setError("");
    setSaving(true);
    try {
      const data = await api(`/briefs/${brief.id}${path}`, { method, body: JSON.stringify(body) });
      setBrief(data);
      fetchVersions(data.id);
      fetchHistory();
      return data;
    } catch (err) {
      setError(err.message);
      return null;
    } finally {
      setSaving(false);
    }
  }

  async function saveEdit(itemId) {
    if (await change(`/items/${itemId}`, "PATCH", { value: editValue })) setEditingId(null);
  }

  async function addItem() {
    if (!newItem.value.trim()) return;
    if (await change("/items", "POST", newItem)) setNewItem({ ...newItem, value: "" });
  }

  async function handleReplyMerge() {
    if (!brief || !replyText.trim()) return;
    const data = await change("/reply", "POST", { reply_text: replyText });
    if (data) {
      setMessage(data.original_text);
      setReplyText("");
    }
  }

  async function handleDelete() {
    if (!brief) return;
    try {
      const res = await fetch(`${API_BASE}/briefs/${brief.id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(`Delete failed (${res.status})`);
      setBrief(null);
      setHistory((items) => items.filter((item) => item.id !== brief.id));
      setVersions([]);
      setActiveQuote("");
      setReplyText("");
      setVersions([]);
      fetchHistory();
    } catch {
      setError("Failed to delete brief.");
    }
  }

  function copyQuestions() {
    if (!brief || !brief.questions.length) return;
    const lines = [
      "Hi! Before I start, can you help me with a few things?",
      ...brief.questions.map((q, idx) => `${idx + 1}. ${q.text}`),
    ];
    navigator.clipboard.writeText(lines.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  async function handleExportMarkdown() {
    if (!brief) return;
    setError("");
    try {
      const res = await fetch(`${API_BASE}/briefs/${brief.id}/export`);
      if (!res.ok) throw new Error();
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `brief-${brief.id}.md`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError("Failed to export the brief.");
    }
  }

  function renderHighlightedText(text, quote) {
    if (!quote || !quote.trim()) return text;
    const lowerText = text.toLowerCase();
    const lowerQuote = quote.toLowerCase();
    const idx = lowerText.indexOf(lowerQuote);
    if (idx === -1) return text;

    return (
      <>
        {text.slice(0, idx)}
        <mark className="highlight-quote">
          {text.slice(idx, idx + quote.length)}
        </mark>
        {text.slice(idx + quote.length)}
      </>
    );
  }

  const tracked = (brief?.items || []).filter(
    (i) => ["pages_and_features", "definition_of_done"].includes(i.category) && i.label !== "MISSING"
  );

  return (
    <div className="app">
      <header className="topbar">

        <div>
          <h1>BriefReady</h1>
          <p className="subtitle">Stop building on guesses. Show the proof, or ask the client.</p>
        </div>
                {brief && (
          <div className="topbar-actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={handleExportMarkdown}
            >
              Export .md
            </button>
            <button className="btn-danger" onClick={handleDelete}>
              Delete Brief #{brief.id}
            </button>
          </div>
        )}

      </header>

      {error && <div className="banner-error" role="alert">{error}</div>}
      {brief?.extraction_mode === "demo" && (
        <div className="banner-demo">Demo extractor used (no Gemini key). Results are limited.</div>
      )}

      {history.length > 0 && (
        <div className="history-bar">
          <span className="history-label">Saved briefs:</span>
          {history.map((h) => (
            <button
              key={h.id}
              type="button"
              className={`history-chip ${brief?.id === h.id ? "history-chip-active" : ""}`}
              onClick={() => loadBriefById(h.id)}
            >
              #{h.id}
            </button>
          ))}
        </div>
      )}

      <main className="split-layout">


        {/* LEFT PANE: Original client message */}
        <section className="pane left-pane">
          <h2>Client message</h2>
          <p className="privacy-note">
            Do not paste passwords or payment details. Text is sent to your backend API for analysis.
          </p>

          <form onSubmit={handleAnalyze}>
            <textarea
              rows={7}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Paste the client's raw message here..."
            />
            <button type="submit" className="btn-primary" disabled={loading}>
              {loading ? "Analyzing..." : "Generate Brief"}
            </button>
          </form>

          {brief && (
            <>
              <div className="proof-viewer">
                <h3>Source proof viewer</h3>
                <p className="hint">Click any item on the right to highlight its quote here.</p>
                <div className="original-box">
                  {renderHighlightedText(brief.original_text, activeQuote)}
                </div>
              </div>

              <div className="reply-box">
                <h3>Paste client reply (Update brief)</h3>
                <textarea
                  rows={3}
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder="e.g., Launch date is 15 January. I will send photos on Friday."
                />
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={handleReplyMerge}
                  disabled={saving || !replyText.trim()}
                >
                  Merge Reply
                </button>
              </div>
            </>
          )}
        </section>

        {/* RIGHT PANE: Review brief & questions */}
        <section className="pane right-pane">
          {!brief ? (
            <div className="empty-state">
              Paste a client message on the left and click <strong>Generate Brief</strong> to see Confirmed, Draft, and Missing items.
            </div>
          ) : (
            <>
              <div className="section-header">
                <h2>From message to agreement</h2>
                <span className="meta">
                  {brief.deliverables.length} confirmed deliverable{brief.deliverables.length === 1 ? "" : "s"}
                </span>
              </div>

              <div className="cards-list">
                {brief.items.map((item) => {
                  const isEditing = editingId === item.id;
                  return (
                    <div
                      key={item.id}
                      className={`card label-${item.label.toLowerCase()} ${
                        activeQuote && item.source_quote === activeQuote ? "card-active" : ""
                      }`}
                      onClick={() => {
                        const quote = item.source_quote || item.conflict_quote;
                        if (quote) setActiveQuote(quote);
                      }}
                    >
                      <div className="card-top">
                        <strong>{item.category.replaceAll("_", " ")}</strong>
                        <span className={`badge badge-${item.label.toLowerCase()}`}>
                          {item.label}
                        </span>
                        {item.needs_clarification && <span className="badge badge-draft">Needs clarification</span>}
                      </div>

                      {isEditing ? (
                        <div className="edit-form" onClick={(e) => e.stopPropagation()}>
                          <textarea
                            rows={3}
                            maxLength={500}
                            value={editValue}
                            onChange={(e) => setEditValue(e.target.value)}
                            aria-label="Requirement"
                          />
                          <p className="hint">
                            Saving a change marks this Draft. Only a client reply can confirm it. Clearing it marks it Missing.
                          </p>
                          <div className="edit-actions">
                            <button className="btn-primary" onClick={() => saveEdit(item.id)} disabled={saving}>
                              Save
                            </button>
                            <button className="btn-secondary" onClick={() => setEditingId(null)}>
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
                          <p className="item-value">{item.value}</p>
                          {item.source === "manual" && (
                            <p className="manual-line">Manually proposed, not approved by the client</p>
                          )}
                          {item.source_quote && (
                            <p className="quote-line">
                              {item.source === "manual" ? "Related client wording" : "Client quote"}: &ldquo;{item.source_quote}&rdquo;
                            </p>
                          )}
                          {item.conflict_quote && (
                            <p className="conflict-line">
                              {item.pending_value ? `Pending: ${item.pending_value}. ` : ""}Client said: &ldquo;{item.conflict_quote}&rdquo;
                            </p>
                          )}
                          {(item.evidence || []).filter((e) => e.relation === "superseded").map((e) => (
                            <p className="old-quote" key={e.quote}>Earlier client wording: &ldquo;{e.quote}&rdquo;</p>
                          ))}
                          {item.question && (item.needs_clarification || item.label === "MISSING") && (
                            <p className="ask-line">Ask: {item.question}</p>
                          )}
                          <button
                            className="btn-link"
                            onClick={(e) => {
                              e.stopPropagation();
                              startEdit(item);
                            }}
                          >
                            Edit
                          </button>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>

              <div className="add-row">
                <select
                  value={newItem.category}
                  onChange={(e) => setNewItem({ ...newItem, category: e.target.value })}
                  aria-label="Type"
                >
                  <option value="definition_of_done">Acceptance criterion</option>
                  <option value="pages_and_features">Page or feature</option>
                </select>
                <input
                  value={newItem.value}
                  maxLength={500}
                  placeholder="Propose a new one (saved as Draft)"
                  onChange={(e) => setNewItem({ ...newItem, value: e.target.value })}
                  onKeyDown={(e) => e.key === "Enter" && !saving && addItem()}
                />
                <button type="button" className="btn-secondary" onClick={addItem} disabled={saving || !newItem.value.trim()}>
                  Add
                </button>
              </div>

              <div className="summary-grid">
                <div className="panel">
                  <h3>Delivery tracking</h3>
                  <p className="hint">Tick only finished work. This does not change client confirmation.</p>
                  {tracked.length === 0 ? (
                    <p className="muted">No pages, features or acceptance criteria yet.</p>
                  ) : (
                    <ul className="delivery-list">
                      {tracked.map((item) => (
                        <li key={item.id}>
                          <label>
                            <input
                              type="checkbox"
                              checked={item.delivery_status === "done"}
                              disabled={saving}
                              onChange={(e) =>
                                change(`/items/${item.id}/delivery`, "PATCH", {
                                  delivery_status: e.target.checked ? "done" : "not_started",
                                })
                              }
                            />{" "}
                            {item.value}
                          </label>
                          <small>
                            {item.category === "definition_of_done" ? "Acceptance criterion" : "Page or feature"}. Requirement: {item.label}. {DELIVERY[item.delivery_status]}.
                          </small>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {versions.length > 0 && (
                  <div className="panel versions-panel">
                    <h3>Version history</h3>
                    <ul>
                      {versions.map((v) => (
                        <li key={v.id}>
                          <strong>{v.changes_summary}</strong>{" "}
                          <time dateTime={v.created_at}>{new Date(v.created_at).toLocaleString()}</time>
                          {v.client_reply && <p className="quote-line">Client reply: &ldquo;{v.client_reply}&rdquo;</p>}
                          {v.changes === null && <p className="old-quote">No field-level changes were recorded.</p>}
                          {(v.changes || []).filter((c) => FIELDS[c.field]).map((c, n) => (
                            <p className="history-change" key={n}>
                              {c.category.replaceAll("_", " ")} #{c.item_id}, {FIELDS[c.field]}: {shown(c.old)} → {shown(c.new)} ({SOURCES[c.source]})
                              {c.field === "value" && c.old_quote && <span> Previous quote: &ldquo;{c.old_quote}&rdquo;</span>}
                            </p>
                          ))}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="panel">
                  <div className="panel-head">
                    <h3>Questions to send</h3>
                    <button className="btn-secondary" onClick={copyQuestions}>
                      {copied ? "Copied!" : "Copy Questions"}
                    </button>
                  </div>
                  {brief.questions.length === 0 ? (
                    <p className="muted">No open questions.</p>
                  ) : (
                    <ol>
                      {brief.questions.map((q) => (
                        <li key={q.id}>
                          <span className="priority-tag">P{q.priority}</span> {q.text}
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              </div>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
