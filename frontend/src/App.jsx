import { useEffect, useRef, useState } from "react";
import "./App.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8001";
const SAMPLE_MESSAGE = "Hi, I need a website for my bakery with a menu and contact page. Should look modern. Need it before the festival.";
const PLACEHOLDER = "To be confirmed";
const DELIVERY = { not_started: "Not started", done: "Delivered" };
const FIELDS = { value: "Value", label: "Status", source_quote: "Client quote", conflict_quote: "Conflicting quote", pending_value: "Pending value", delivery_status: "Delivery", deleted: "Deleted requirement", dismissed: "Dismissed" };
const VIEWS = [
  { id: "dashboard", label: "Dashboard", icon: "grid" },
  { id: "workspace", label: "Project workspace", icon: "layers" },
  { id: "proof", label: "Proof X-ray", icon: "scan" },
  { id: "communication", label: "Client communication", icon: "message" },
  { id: "timeline", label: "Decision timeline", icon: "clock" },
  { id: "export", label: "Export centre", icon: "download" },
];

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...options, headers: { "Content-Type": "application/json", ...options.headers } });
  } catch {
    const error = new Error("Could not reach the backend. Check that the API server is running.");
    error.status = 0;
    throw error;
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`;
    const messages = {
      400: detail || "The request could not be processed.",
      404: "That brief or requirement no longer exists. Reload your saved briefs.",
      409: "This brief changed while the reply was being analyzed. Reload the latest version before retrying.",
      500: "The backend hit an unexpected error. Reload the brief before retrying.",
    };
    const error = new Error(messages[res.status] || detail);
    error.status = res.status;
    throw error;
  }
  return res;
}

async function api(path, options = {}) {
  const res = await request(path, options);
  return res.status === 204 ? null : res.json();
}

function Icon({ name, size = 18 }) {
  const common = { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></>,
    layers: <><path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/></>,
    scan: <><path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M7 12h10M12 7v10"/></>,
    message: <><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l-1-4.5A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 11h8M8 14h5"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    download: <><path d="M12 3v12m-4-4 4 4 4-4"/><path d="M5 17v3h14v-3"/></>,
    plus: <><path d="M12 5v14M5 12h14"/></>,
    arrow: <><path d="M5 12h14m-6-6 6 6-6 6"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    spark: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="m19 15 .7 2.3L22 18l-2.3.7L19 21l-.7-2.3L16 18l2.3-.7L19 15Z"/></>,
    external: <><path d="M14 4h6v6m0-6-9 9"/><path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/></>,
  };
  return <svg {...common}>{paths[name] || paths.spark}</svg>;
}

function ParticleSphere() {
  const canvasRef = useRef(null);
  const pointerRef = useRef({ x: 0, y: 0, active: false });
  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d", { alpha: true });
    if (!canvas || !context) return undefined;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const sphere = { width: 0, height: 0, dpr: 1, visible: true, frame: 0, last: 0, rotation: 0 };
    let particles = [];
    let edges = [];
    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      sphere.width = rect.width;
      sphere.height = rect.height;
      sphere.dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(rect.width * sphere.dpr);
      canvas.height = Math.round(rect.height * sphere.dpr);
      context.setTransform(sphere.dpr, 0, 0, sphere.dpr, 0, 0);
      const count = rect.width < 480 ? 320 : Math.min(760, Math.max(480, Math.round(rect.width * .86)));
      particles = Array.from({ length: count }, (_, i) => {
        const y = 1 - (i / (count - 1)) * 2;
        const radius = Math.sqrt(1 - y * y);
        const angle = i * Math.PI * (3 - Math.sqrt(5));
        const x = Math.cos(angle) * radius;
        const phi = (Math.atan2(y, x) + Math.PI * 2) % (Math.PI * 2);
        const hueStops = [28, 326, 275, 218];
        return { x, y, z: Math.sin(angle) * radius, hue: hueStops[Math.floor(phi / (Math.PI / 2))], phase: (i % 13) * .47 };
      });
      edges = [];
      const near = rect.width < 480 ? .235 : .185;
      for (let i = 0; i < particles.length; i += 1) {
        for (let j = i + 1; j < particles.length; j += 1) {
          const a = particles[i]; const b = particles[j];
          const d = (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2;
          if (d < near * near) edges.push([i, j, d]);
        }
      }
      draw(sphere.last || performance.now());
    };
    const draw = (now) => {
      if (!sphere.visible) return;
      if (!reduced && now - sphere.last < 32) {
        sphere.frame = requestAnimationFrame(draw);
        return;
      }
      const dt = sphere.last ? Math.min((now - sphere.last) / 1000, .05) : .016;
      sphere.last = now;
      const w = sphere.width; const h = sphere.height;
      context.clearRect(0, 0, w, h);
      const pointer = pointerRef.current;
      sphere.rotation += dt * (pointer.active ? .18 : .27);
      const tilt = (pointer.active ? pointer.y * .18 : .12) + Math.sin(now * .00035) * .035;
      const yaw = sphere.rotation + (pointer.active ? pointer.x * .24 : 0);
      const cy = Math.cos(yaw); const sy = Math.sin(yaw); const cx = Math.cos(tilt); const sx = Math.sin(tilt);
      const radius = Math.min(w * .47, h * .43);
      const glow = context.createRadialGradient(w * .49, h * .47, radius * .05, w * .51, h * .52, radius * 1.18);
      glow.addColorStop(0, "rgba(174, 107, 255, .15)");
      glow.addColorStop(.5, "rgba(98, 103, 255, .10)");
      glow.addColorStop(1, "rgba(31, 39, 91, 0)");
      context.fillStyle = glow;
      context.beginPath(); context.ellipse(w * .51, h * .52, radius * 1.13, radius * .99, 0, 0, Math.PI * 2); context.fill();
      const projected = particles.map((p) => {
        const organic = 1 + Math.sin(now * .0011 + p.phase) * .018 + Math.cos(now * .0007 + p.hue) * .012;
        const x = (p.x * cy - p.z * sy) * organic;
        const z0 = (p.x * sy + p.z * cy) * organic;
        const y = (p.y * cx - z0 * sx) * organic;
        const z = (p.y * sx + z0 * cx) * organic;
        const perspective = 2.75 / (2.75 - z * .42);
        return { x: w * .51 + x * radius * perspective, y: h * .51 + y * radius * perspective, z, hue: p.hue, scale: perspective, phase: p.phase };
      });
      for (const [ai, bi, distance] of edges) {
        const a = projected[ai]; const b = projected[bi];
        const depth = (a.z + b.z + 2) / 4;
        const alpha = Math.max(0, (.24 - distance) * 2.15) * (.035 + depth * .43);
        const hue = (a.hue + b.hue) / 2;
        context.strokeStyle = `hsla(${hue}, 100%, ${63 + depth * 11}%, ${alpha})`;
        context.lineWidth = .45 + depth * .65;
        context.beginPath(); context.moveTo(a.x, a.y); context.lineTo(b.x, b.y); context.stroke();
      }
      for (const p of projected) {
        const depth = (p.z + 1) / 2;
        const color = p.hue + Math.sin(p.phase) * 9;
        const size = .85 + depth * 1.7;
        if (p.phase % 2 < 1.12) {
          context.fillStyle = `hsla(${color}, 100%, 65%, ${.08 + depth * .12})`;
          context.beginPath(); context.arc(p.x, p.y, size * (3.2 + depth * 1.5), 0, Math.PI * 2); context.fill();
        }
        context.fillStyle = `hsla(${color}, 100%, ${68 + depth * 14}%, ${.5 + depth * .48})`;
        context.beginPath(); context.arc(p.x, p.y, size, 0, Math.PI * 2); context.fill();
      }
      if (!reduced) sphere.frame = requestAnimationFrame(draw);
    };
    const onPointer = (event) => {
      const rect = canvas.getBoundingClientRect();
      pointerRef.current = { x: (event.clientX - rect.left) / rect.width * 2 - 1, y: (event.clientY - rect.top) / rect.height * 2 - 1, active: true };
    };
    const onLeave = () => { pointerRef.current.active = false; };
    const observer = new IntersectionObserver(([entry]) => {
      sphere.visible = entry.isIntersecting && !document.hidden;
      cancelAnimationFrame(sphere.frame);
      if (sphere.visible && !reduced) sphere.frame = requestAnimationFrame(draw);
      else if (sphere.visible) draw(performance.now());
    }, { threshold: .05 });
    const onVisibility = () => {
      sphere.visible = !document.hidden && canvas.getBoundingClientRect().bottom > 0 && canvas.getBoundingClientRect().top < window.innerHeight;
      cancelAnimationFrame(sphere.frame);
      if (sphere.visible && !reduced) sphere.frame = requestAnimationFrame(draw);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    observer.observe(canvas);
    canvas.addEventListener("pointermove", onPointer);
    canvas.addEventListener("pointerleave", onLeave);
    document.addEventListener("visibilitychange", onVisibility);
    resize();
    if (!reduced) sphere.frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(sphere.frame); observer.disconnect(); ro.disconnect();
      canvas.removeEventListener("pointermove", onPointer); canvas.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);
  return <canvas className="particle-sphere" ref={canvasRef} aria-hidden="true" />;
}

function StatusPill({ status }) {
  const name = status === "CONFIRMED" ? "Confirmed" : status === "MISSING" ? "Missing" : "Draft";
  return <span className={`status-pill status-${name.toLowerCase()}`}><i />{name}</span>;
}

function ReadinessRing({ value }) {
  return <div className="readiness-ring" style={{ "--readiness": `${value * 3.6}deg` }}><div><b>{value}%</b><span>ready</span></div></div>;
}

export default function App() {
  const [message, setMessage] = useState(SAMPLE_MESSAGE);
  const [brief, setBrief] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [conflictBriefId, setConflictBriefId] = useState(null);
  const [activeQuote, setActiveQuote] = useState("");
  const [replyText, setReplyText] = useState("");
  const [history, setHistory] = useState([]);
  const [versions, setVersions] = useState([]);
  const [view, setView] = useState("dashboard");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [editValue, setEditValue] = useState("");
  const [newItem, setNewItem] = useState({ category: "definition_of_done", value: "" });
  const [tone, setTone] = useState("Friendly");
  const [copiedMessage, setCopiedMessage] = useState(false);

  async function fetchHistory() {
    try { setHistory(await api("/briefs")); } catch (err) { setError(err.message); }
  }
  async function fetchVersions(briefId) {
    try { setVersions(await api(`/briefs/${briefId}/versions`)); } catch (err) { setVersions([]); setError(err.message); }
  }
  async function loadBriefById(briefId, { preserveReply = false } = {}) {
    setError(""); setNotice(""); setActiveQuote(""); setEditingId(null);
    if (!preserveReply) setReplyText("");
    try {
      const data = await api(`/briefs/${briefId}`);
      setBrief(data); setMessage(data.original_text); fetchVersions(data.id); setConflictBriefId(null); setView("workspace");
    } catch (err) { setError(err.message); }
  }
  useEffect(() => {
    let mounted = true;
    api("/briefs").then((items) => { if (mounted) setHistory(items); }).catch((err) => { if (mounted) setError(err.message); });
    return () => { mounted = false; };
  }, []);

  async function handleAnalyze(event) {
    event.preventDefault(); setError("");
    if (!message.trim()) { setError("Please paste a client message first."); return; }
    if (brief && message.trim() === brief.original_text.trim()) { setError("This message is already saved in this brief. Add a client reply or edit the message before creating another brief."); return; }
    setLoading(true); setActiveQuote(""); setEditingId(null); setReplyText("");
    try {
      const data = await api("/briefs", { method: "POST", body: JSON.stringify({ original_text: message }) });
      setBrief(data); fetchVersions(data.id); fetchHistory(); setView("workspace");
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }
  function startNewBrief() {
    setBrief(null); setVersions([]); setActiveQuote(""); setReplyText(""); setEditingId(null); setMessage(""); setError(""); setNotice(""); setView("workspace");
  }
  function startEdit(item) { setEditingId(item.id); setEditValue(item.value === PLACEHOLDER ? "" : item.value); }
  async function change(path, method, body) {
    setError(""); setSaving(true);
    try {
      const data = await api(`/briefs/${brief.id}${path}`, { method, body: body === undefined ? undefined : JSON.stringify(body) });
      setBrief(data); fetchVersions(data.id); fetchHistory(); return data;
    } catch (err) { setError(err.message); if (err.status === 409) setConflictBriefId(brief.id); return null; }
    finally { setSaving(false); }
  }
  async function saveEdit(itemId) { if (await change(`/items/${itemId}`, "PATCH", { value: editValue })) setEditingId(null); }
  async function addItem() { if (newItem.value.trim() && await change("/items", "POST", newItem)) setNewItem({ ...newItem, value: "" }); }
  async function handleReplyMerge() {
    if (!brief || !replyText.trim()) return;
    const data = await change("/reply", "POST", { reply_text: replyText });
    if (data) {
      setMessage(data.original_text); setReplyText("");
      setNotice(data.reply_outcome === "no_change"
        ? `Reply saved with no requirement changes${data.reply_audit_location === "version_history" ? " · preserved in the decision timeline" : ""}.`
        : `Reply reconciled${data.reply_audit_location === "version_history" ? " · reply preserved in the decision timeline" : ""}.`);
      setConflictBriefId(null);
    }
  }
  async function handleDismiss(item) {
    if (await change(`/items/${item.id}/dismiss`, "PATCH")) setNotice("Requirement dismissed. Its evidence and history are preserved.");
  }
  async function handleReopen(item) {
    if (await change(`/items/${item.id}`, "PATCH", { value: item.value })) setNotice("Requirement reopened.");
  }
  async function handleDeleteItem(item) {
    if (!window.confirm(`Permanently delete “${item.value}”? Its evidence will remain in version history.`)) return;
    setSaving(true); setError("");
    try {
      await api(`/briefs/${brief.id}/items/${item.id}`, { method: "DELETE" });
      const data = await api(`/briefs/${brief.id}`); setBrief(data); await fetchVersions(data.id); fetchHistory();
      setNotice("Requirement deleted. Its previous value and evidence remain in version history.");
    } catch (err) { setError(err.message); } finally { setSaving(false); }
  }
  async function handleDeleteBrief() {
    if (!brief || !window.confirm(`Delete Brief #${brief.id} and its saved requirements and history?`)) return;
    try {
      await api(`/briefs/${brief.id}`, { method: "DELETE" });
      setBrief(null); setHistory((items) => items.filter((item) => item.id !== brief.id)); setVersions([]); setActiveQuote(""); setReplyText(""); setView("dashboard"); fetchHistory();
    } catch (err) { setError(err.message); }
  }
  function questionsText() {
    if (!brief?.questions.length) return "No open questions right now. The current brief has no missing details to clarify.";
    return ["Hi! Before I get started, could you help me clarify a few things?", ...brief.questions.map((q, i) => `${i + 1}. ${q.text}`), "Thanks!"] .join("\n");
  }
  async function copyText(text, _kind) {
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard API unavailable");
      await navigator.clipboard.writeText(text);
      setCopiedMessage(true); setTimeout(() => setCopiedMessage(false), 1800);
      setError("");
    } catch { setError("Could not copy to clipboard. Check browser permissions and try again."); }
  }
  async function handleExportMarkdown() {
    if (!brief) return;
    setError("");
    try {
      const res = await request(`/briefs/${brief.id}/export`);
      const url = URL.createObjectURL(await res.blob()); const link = document.createElement("a");
      link.href = url; link.download = `brief-${brief.id}.md`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("Your Markdown brief is ready to share.");
    } catch (err) { setError(err.message); }
  }
  function renderHighlightedText(text, quote) {
    if (!quote?.trim()) return text;
    const idx = text.toLowerCase().indexOf(quote.toLowerCase());
    if (idx < 0) return text;
    return <>{text.slice(0, idx)}<mark className="highlight-quote">{text.slice(idx, idx + quote.length)}</mark>{text.slice(idx + quote.length)}</>;
  }

  const activeItems = (brief?.items || []).filter((item) => !item.dismissed);
  const confirmed = activeItems.filter((item) => item.label === "CONFIRMED").length;
  const drafts = activeItems.filter((item) => item.label === "DRAFT").length;
  const missing = activeItems.filter((item) => item.label === "MISSING").length;
  const readiness = activeItems.length ? Math.round(confirmed / activeItems.length * 100) : 0;
  const tracked = activeItems.filter((i) => ["pages_and_features", "definition_of_done"].includes(i.category) && i.label !== "MISSING");
  const communicationMessage = (() => {
    const questions = brief?.questions || [];
    if (tone === "Formal") return `Hello,\n\nTo ensure we are aligned before proceeding, could you please clarify the following?\n${questions.map((q, i) => `${i + 1}. ${q.text}`).join("\n")}\n\nThank you.`;
    if (tone === "Hinglish") return `Hi! Project start karne se pehle kuch details confirm karni thi:\n${questions.map((q, i) => `${i + 1}. ${q.text}`).join("\n")}\n\nAap jab free ho, bata dena. Thanks!`;
    return questionsText();
  })();
  const currentView = VIEWS.find((item) => item.id === view) || VIEWS[0];

  function navTo(next) { setView(next); setMobileNavOpen(false); setError(""); }
  function renderItemCard(item) {
    const isEditing = editingId === item.id;
    return <article key={item.id} className={`requirement-card ${item.dismissed ? "is-dismissed" : ""} ${activeQuote && (item.source_quote === activeQuote || item.conflict_quote === activeQuote) ? "is-selected" : ""}`} onClick={() => { const quote = item.source_quote || item.conflict_quote; if (quote) setActiveQuote(quote); }}>
      <div className="requirement-head"><div className="requirement-title"><span className={`category-icon cat-${item.category}`}><Icon name={item.category === "pages_and_features" ? "layers" : "check"} size={15}/></span><div><span className="eyebrow">{item.category.replaceAll("_", " ")}</span><h3>{item.value}</h3></div></div><StatusPill status={item.label}/></div>
      {item.dismissed && <div className="dismissed-note">Dismissed from this brief · evidence and history retained</div>}
      {item.source === "manual" && <p className="manual-note">Manually proposed · awaiting client confirmation</p>}
      {item.source_quote && <button className="evidence-quote" type="button" onClick={(event) => { event.stopPropagation(); setActiveQuote(item.source_quote); }}><span>↳</span> “{item.source_quote}”</button>}
      {item.conflict_quote && <div className="conflict-box"><b>Unresolved decision</b><span>{item.pending_value ? `Proposed: ${item.pending_value}. ` : ""}Client said: “{item.conflict_quote}”</span></div>}
      {(item.evidence || []).filter((e) => e.relation === "superseded").map((e) => <p className="historical-evidence" key={e.quote}><span>Previous evidence</span> “{e.quote}”</p>)}
      {item.question && (item.needs_clarification || item.label === "MISSING") && <p className="clarify-line"><b>Open question</b>{item.question}</p>}
      {isEditing ? <div className="edit-form" onClick={(event) => event.stopPropagation()}><textarea rows="3" maxLength="500" value={editValue} onChange={(event) => setEditValue(event.target.value)} aria-label="Requirement value"/><div className="inline-actions"><button className="button button-primary" onClick={() => saveEdit(item.id)} disabled={saving}>Save changes</button><button className="button button-quiet" onClick={() => setEditingId(null)}>Cancel</button></div></div> : <div className="card-actions"><button className="text-action" onClick={(event) => { event.stopPropagation(); startEdit(item); }}>Edit</button>{item.dismissed ? <button className="text-action" onClick={(event) => { event.stopPropagation(); handleReopen(item); }} disabled={saving}>Reopen</button> : <button className="text-action" onClick={(event) => { event.stopPropagation(); handleDismiss(item); }} disabled={saving}>Dismiss</button>}<button className="text-action text-danger" onClick={(event) => { event.stopPropagation(); handleDeleteItem(item); }} disabled={saving}>Delete</button></div>}
    </article>;
  }

  function renderDashboard() {
    const totalQuestions = brief?.questions.length || 0;
    return <div className="view-content dashboard-view">
      <section className="hero-card">
        <div className="hero-ribbon ribbon-one"/><div className="hero-ribbon ribbon-two"/><div className="hero-ribbon ribbon-three"/>
        <div className="hero-copy"><span className="overline"><span className="live-dot"/> YOUR PROJECT CLARITY STUDIO</span><h1>Make every<br/><em>yes</em> mean yes.</h1><p>Turn scattered client messages into a brief your whole team can trust.</p><div className="hero-actions"><button className="button button-dark" onClick={startNewBrief}><Icon name="plus" size={16}/> Create a brief</button>{brief && <button className="button button-hero-ghost" onClick={() => navTo("workspace")}>Open current project <Icon name="arrow" size={16}/></button>}</div></div>
        <div className="hero-art"><ParticleSphere/><div className="sphere-orbit orbit-a"/><div className="sphere-orbit orbit-b"/><div className="hero-art-caption"><span className="caption-spark">✳</span><span>Evidence first.<br/><b>Confidence follows.</b></span></div></div>
        <div className="hero-bottom-note"><span>BriefReady</span><span>Less guessing, better work.</span></div>
      </section>
      <section className="dashboard-grid">
        <article className="stat-card readiness-card"><div className="card-topline"><div><span className="eyebrow">PROJECT READINESS</span><h2>{brief ? `Brief #${brief.id}` : "Your next great brief"}</h2></div><span className="soft-icon peach"><Icon name="spark"/></span></div><div className="readiness-content"><ReadinessRing value={readiness}/><div className="readiness-copy"><b>{brief ? (readiness >= 75 ? "Looking clear" : "Room to clarify") : "Start with the signal"}</b><p>{brief ? `${confirmed} confirmed · ${drafts} in review · ${missing} unanswered` : "Bring a client message into focus."}</p><button className="inline-link" onClick={() => navTo(brief ? "proof" : "workspace")}>{brief ? "Review the proof" : "Create your first brief"} <Icon name="arrow" size={14}/></button></div></div><div className="readiness-legend"><span><i className="dot-confirmed"/>Confirmed <b>{confirmed}</b></span><span><i className="dot-draft"/>Draft <b>{drafts}</b></span><span><i className="dot-missing"/>Missing <b>{missing}</b></span></div></article>
        <article className="stat-card question-card"><div className="card-topline"><div><span className="eyebrow">NEXT TO UNBLOCK</span><h2>{totalQuestions ? `${totalQuestions} open question${totalQuestions === 1 ? "" : "s"}` : "Nothing blocking"}</h2></div><span className="soft-icon lilac"><Icon name="message"/></span></div>{totalQuestions ? <><p className="question-teaser">{brief.questions[0].text}</p><button className="inline-link" onClick={() => navTo("communication")}>Prepare a client message <Icon name="arrow" size={14}/></button></> : <p className="quiet-copy">{brief ? "Your current brief has no missing details to clarify." : "Open questions will surface here after you create a brief."}</p>}</article>
      </section>
      <section className="lower-grid"><article className="surface-panel recent-panel"><div className="section-heading"><div><span className="eyebrow">YOUR WORK</span><h2>Recent briefs</h2></div><span className="count-chip">{history.length} saved</span></div>{history.length ? <div className="recent-list">{history.slice(0, 5).map((item, index) => <button className="recent-row" key={item.id} onClick={() => loadBriefById(item.id)}><span className={`project-mark mark-${index % 4}`}>{String(item.id).padStart(2, "0")}</span><span className="recent-main"><b>Brief #{item.id}</b><small>{item.preview}</small></span><span className="recent-date">{new Date(item.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</span><Icon name="arrow" size={16}/></button>)}</div> : <div className="empty-recent"><span className="empty-orb"><Icon name="spark" size={22}/></span><p>Your saved work will appear here.</p><button className="button button-outline" onClick={() => navTo("workspace")}>Start a brief <Icon name="arrow" size={15}/></button></div>}</article><article className="quick-card"><span className="quick-glow"/><div className="quick-icon"><Icon name="scan" size={21}/></div><span className="eyebrow">QUICK ACTION</span><h2>Get the full picture.</h2><p>Inspect the exact words behind every decision and see where certainty ends.</p><button className="button button-light" onClick={() => navTo(brief ? "proof" : "workspace")}>{brief ? "Open Proof X-ray" : "Create a brief first"} <Icon name="arrow" size={15}/></button><span className="quick-watermark">BR</span></article></section>
    </div>;
  }

  function renderWorkspace() {
    return <div className="view-content workspace-view">
      <div className="view-heading"><div><span className="eyebrow">PROJECT WORKSPACE</span><h1>{brief ? `Brief #${brief.id}` : "Start with the client’s words."}</h1><p>{brief ? "A living scope, grounded in what your client actually said." : "Paste the message that kicked things off. BriefReady will organize the signal."}</p></div>{brief && <div className="workspace-heading-actions"><button className="button button-outline" onClick={startNewBrief}><Icon name="plus" size={14}/> New brief</button><button className="button button-outline danger-outline" onClick={handleDeleteBrief}>Delete brief</button></div>}</div>
      {!brief ? <section className="create-layout"><form className="create-card" onSubmit={handleAnalyze}><label className="field-label" htmlFor="client-message">CLIENT MESSAGE</label><textarea id="client-message" className="large-textarea" rows="9" maxLength="5000" value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Paste a client email, chat, or project request…"/><div className="form-foot"><span>{message.length.toLocaleString()} / 5,000 characters</span><span>Keep client secrets out of the brief.</span></div><button className="button button-primary create-submit" type="submit" disabled={loading}>{loading ? <><span className="button-spinner"/> Finding the signal…</> : <>Generate project brief <Icon name="arrow" size={16}/></>}</button></form><aside className="create-aside"><div className="aside-orbit"><Icon name="spark" size={30}/></div><span className="eyebrow">WHAT HAPPENS NEXT</span><h2>From conversation to conviction.</h2><ol className="step-list"><li><i>01</i><span><b>Extract the details</b><small>Requirements, dates, deliverables and open questions.</small></span></li><li><i>02</i><span><b>Trace every claim</b><small>See the exact source words behind each item.</small></span></li><li><i>03</i><span><b>Close the gaps</b><small>Reconcile replies and preserve the decision trail.</small></span></li></ol><div className="privacy-chip"><Icon name="check" size={15}/> Your brief stays in your local workspace</div></aside></section> : <><section className="workspace-summary"><div className="project-summary-copy"><span className="eyebrow">SCOPE AT A GLANCE</span><h2>{brief.deliverables.length} confirmed deliverable{brief.deliverables.length === 1 ? "" : "s"}</h2><p>Review each item, edit a proposal, or clear an open question with the client.</p></div><div className="mini-metrics"><div><b>{confirmed}</b><small>Confirmed</small></div><div><b>{drafts}</b><small>Draft</small></div><div><b>{missing}</b><small>Missing</small></div></div><button className="button button-outline" onClick={() => navTo("proof")}><Icon name="scan" size={16}/> Inspect evidence</button></section><div className="workspace-columns"><section className="workspace-main"><div className="section-heading"><div><span className="eyebrow">REQUIREMENTS</span><h2>Scope & decisions</h2></div><span className="count-chip">{brief.items.length} items</span></div><div className="requirements-list">{brief.items.map((item) => renderItemCard(item))}</div><div className="add-requirement"><div className="add-mark"><Icon name="plus" size={17}/></div><div className="add-controls"><div><span className="eyebrow">ADD A PROPOSAL</span><p>New items begin as a draft for review.</p></div><div className="add-form"><select value={newItem.category} onChange={(event) => setNewItem({ ...newItem, category: event.target.value })} aria-label="Requirement category"><option value="definition_of_done">Acceptance criterion</option><option value="pages_and_features">Page or feature</option></select><input maxLength="500" value={newItem.value} placeholder="Add a requirement…" onChange={(event) => setNewItem({ ...newItem, value: event.target.value })} onKeyDown={(event) => event.key === "Enter" && !saving && addItem()}/><button className="button button-primary" onClick={addItem} disabled={saving || !newItem.value.trim()}>Add item</button></div></div></div></section><aside className="workspace-side"><div className="side-panel source-panel"><div className="panel-title-row"><div><span className="eyebrow">ORIGINAL SOURCE</span><h3>Client message</h3></div><span className="source-spark">✳</span></div><div className="source-text">{renderHighlightedText(brief.original_text, activeQuote)}</div><button className="inline-link" onClick={() => navTo("proof")}>Open Proof X-ray <Icon name="arrow" size={14}/></button></div><div className="side-panel delivery-panel"><div className="panel-title-row"><div><span className="eyebrow">PROGRESS, SEPARATE FROM APPROVAL</span><h3>Delivery tracking</h3></div><span className="soft-icon mint"><Icon name="check" size={16}/></span></div><p className="subtle-copy">Mark finished work here. It does not confirm the requirement with your client.</p>{tracked.length ? <div className="delivery-items">{tracked.map((item) => <label className="delivery-row" key={item.id}><input type="checkbox" checked={item.delivery_status === "done"} disabled={saving} onChange={(event) => change(`/items/${item.id}/delivery`, "PATCH", { delivery_status: event.target.checked ? "done" : "not_started" })}/><span><b>{item.value}</b><small>{item.category === "definition_of_done" ? "Acceptance criterion" : "Page or feature"} · {DELIVERY[item.delivery_status]}</small></span></label>)}</div> : <div className="muted-box">No active items to track yet.</div>}</div></aside></div></>}
    </div>;
  }

  function renderProof() {
    if (!brief) return <EmptyView title="Proof starts with a brief." description="Create a project brief to inspect evidence, source quotes and open gaps." action={() => navTo("workspace")}/>;
    return <div className="view-content proof-view"><div className="view-heading"><div><span className="eyebrow">PROOF X-RAY</span><h1>Show me the words.</h1><p>Every extracted decision stays connected to its source—or marked as a gap.</p></div><span className="proof-seal"><Icon name="scan" size={19}/> EVIDENCE VIEW</span></div><div className="proof-legend"><span><i className="legend-confirmed"/>Grounded and confirmed</span><span><i className="legend-draft"/>Needs a human decision</span><span><i className="legend-missing"/>Not found in the source</span></div><div className="proof-layout"><section className="proof-source"><div className="proof-source-head"><div><span className="eyebrow">SOURCE DOCUMENT</span><h2>Client message</h2></div><span className="source-length">{brief.original_text.length} characters</span></div><div className="xray-text">{renderHighlightedText(brief.original_text, activeQuote)}</div><div className="xray-tip"><span>↗</span> Select a requirement to locate its exact quote.</div></section><section className="proof-items"><div className="section-heading"><div><span className="eyebrow">INTERPRETED SCOPE</span><h2>Evidence map</h2></div><span className="count-chip">{activeItems.length} active</span></div>{brief.items.map((item) => <button type="button" key={item.id} className={`evidence-map-row ${activeQuote === (item.source_quote || item.conflict_quote) ? "selected" : ""} ${item.dismissed ? "is-muted" : ""}`} onClick={() => setActiveQuote(item.source_quote || item.conflict_quote || "")}><span className={`map-rail rail-${item.label.toLowerCase()}`}/><span className="map-copy"><span className="eyebrow">{item.category.replaceAll("_", " ")}{item.dismissed ? " · DISMISSED" : ""}</span><b>{item.value}</b>{item.source_quote ? <small className="map-quote">“{item.source_quote}”</small> : item.label === "MISSING" ? <small className="map-quote no-proof">No supporting quote found in source</small> : null}{item.conflict_quote && <small className="map-conflict">↳ Client conflict: “{item.conflict_quote}”</small>}{(item.evidence || []).filter((e) => e.relation === "superseded").map((e) => <small className="map-old" key={e.quote}>Previous: “{e.quote}”</small>)}</span><StatusPill status={item.label}/></button>)}</section></div></div>;
  }

  function renderCommunication() {
    if (!brief) return <EmptyView title="Make the next message count." description="Once you have a brief, we can shape its open questions into a client-ready note." action={() => navTo("workspace")}/>;
    const waUrl = `https://wa.me/?text=${encodeURIComponent(communicationMessage)}`;
    return <div className="view-content communication-view"><div className="view-heading"><div><span className="eyebrow">CLIENT COMMUNICATION</span><h1>Ask with confidence.</h1><p>Turn open questions into a clear, considerate next step.</p></div><span className="soft-icon coral large-soft"><Icon name="message" size={21}/></span></div><div className="communication-grid"><section className="compose-panel"><div className="compose-heading"><div><span className="eyebrow">YOUR MESSAGE</span><h2>Choose your tone</h2></div><span className="question-count">{brief.questions.length} questions</span></div><div className="tone-selector" role="group" aria-label="Message tone">{["Friendly", "Formal", "Hinglish"].map((option) => <button key={option} className={tone === option ? "tone-active" : ""} onClick={() => setTone(option)}>{option === "Friendly" ? "☀" : option === "Formal" ? "✧" : "◉"} <span>{option}</span></button>)}</div><label className="field-label" htmlFor="communication-draft">CLIENT-READY DRAFT</label><textarea id="communication-draft" className="message-draft" value={communicationMessage} readOnly rows={Math.max(7, Math.min(12, brief.questions.length + 4))}/><div className="compose-actions"><button className="button button-primary" onClick={() => copyText(communicationMessage, "message")}><Icon name="check" size={15}/>{copiedMessage ? "Copied" : "Copy message"}</button><a className="button button-whatsapp" href={waUrl} target="_blank" rel="noreferrer"><Icon name="external" size={15}/> Open in WhatsApp</a></div><p className="compose-footnote">WhatsApp opens with this draft prefilled. Review it before sending.</p></section><aside className="reply-workflow"><div className="reply-step"><span className="step-number">01</span><div><span className="eyebrow">RECEIVED A REPLY?</span><h3>Bring it back here.</h3><p>Paste the client’s exact words and reconcile them against the current brief.</p></div></div><textarea rows="5" value={replyText} onChange={(event) => setReplyText(event.target.value)} placeholder="Paste your client's reply here…"/><button className="button button-dark full-button" onClick={handleReplyMerge} disabled={saving || !replyText.trim()}>{saving ? "Reconciling…" : "Merge reply into brief"}<Icon name="arrow" size={15}/></button><div className="reply-safety"><Icon name="spark" size={16}/><span>Ambiguous replies stay in draft. Your earlier agreements remain visible.</span></div>{notice && <div className="inline-notice">{notice}</div>}</aside></div></div>;
  }

  function renderTimeline() {
    if (!brief) return <EmptyView title="A clear trail starts here." description="Create a brief to see client replies, requirement changes and preserved decisions." action={() => navTo("workspace")}/>;
    return <div className="view-content timeline-view"><div className="view-heading"><div><span className="eyebrow">DECISION TIMELINE</span><h1>Nothing gets lost.</h1><p>Replies and requirement changes stay connected to the history that shaped this brief.</p></div><span className="timeline-total">{versions.length}<small> events</small></span></div><div className="timeline-list">{versions.length ? versions.map((version, index) => <article className="timeline-event" key={version.id}><div className="timeline-rail"><span className={index === 0 ? "timeline-node node-current" : "timeline-node"}/>{index < versions.length - 1 && <i/>}</div><div className="timeline-card"><div className="timeline-event-head"><div><span className="eyebrow">{version.client_reply ? "CLIENT REPLY" : index === versions.length - 1 ? "BRIEF CREATED" : "REQUIREMENT UPDATE"}</span><h2>{version.changes_summary}</h2></div><time dateTime={version.created_at}>{new Date(version.created_at).toLocaleString()}</time></div>{version.client_reply && <blockquote>“{version.client_reply}”</blockquote>}{version.changes === null && <p className="quiet-copy">No field-level changes were recorded for this event.</p>}{(version.changes || []).length === 0 && version.client_reply && <p className="no-change-chip"><Icon name="check" size={13}/> Reply saved · no requirement changes</p>}{(version.changes || []).filter((changeItem) => FIELDS[changeItem.field]).map((changeItem, n) => <div className="timeline-change" key={`${changeItem.item_id}-${changeItem.field}-${n}`}><span className="change-category">{changeItem.category?.replaceAll("_", " ") || "Requirement"} · #{changeItem.item_id}</span>{changeItem.field === "deleted" ? <p>Requirement removed: {changeItem.old?.value}. Its evidence remains in this history record.</p> : changeItem.field === "dismissed" ? <p>Requirement dismissed; it can be reopened from the workspace.</p> : <p><b>{FIELDS[changeItem.field]}</b> <span>{changeItem.old === null ? "(none)" : DELIVERY[changeItem.old] || String(changeItem.old)}</span><i>→</i><span>{changeItem.new === null ? "(none)" : DELIVERY[changeItem.new] || String(changeItem.new)}</span></p>}{changeItem.old_quote && <small>Previous evidence: “{changeItem.old_quote}”</small>}{changeItem.quote && <small>Reply evidence: “{changeItem.quote}”</small>}</div>)}</div></article>) : <div className="empty-panel">No timeline events have been recorded yet.</div>}</div></div>;
  }

  function renderExport() {
    if (!brief) return <EmptyView title="Make a brief worth sharing." description="Create a brief first. Then preview its client-ready structure and export Markdown." action={() => navTo("workspace")}/>;
    return <div className="view-content export-view"><div className="view-heading"><div><span className="eyebrow">EXPORT CENTRE</span><h1>Ready to hand off.</h1><p>A concise project brief, with evidence and open questions in the right places.</p></div><button className="button button-primary" onClick={handleExportMarkdown}><Icon name="download" size={16}/> Download Markdown</button></div><div className="export-grid"><aside className="export-tools"><div className="export-icon"><Icon name="download" size={23}/></div><span className="eyebrow">MARKDOWN EXPORT</span><h2>Portable by design.</h2><p>Download the current requirements, quotes, delivery status and decision history as a Markdown file.</p><button className="button button-dark full-button" onClick={handleExportMarkdown}>Export brief <Icon name="arrow" size={15}/></button><div className="export-includes"><span>Included in your export</span><p><Icon name="check" size={14}/> Evidence-backed requirements</p><p><Icon name="check" size={14}/> Questions that still need answers</p><p><Icon name="check" size={14}/> Delivery state and version history</p></div><p className="sensitive-note">Client messages may contain sensitive details. Share the file with its intended recipients.</p></aside><section className="preview-frame"><div className="preview-window-bar"><span/><span/><span/><b>BRIEF PREVIEW</b><small>Markdown</small></div><div className="client-preview"><div className="preview-brand"><span className="brand-glyph">b.</span><div><b>BriefReady</b><small>Project clarity, in writing</small></div><span className="preview-badge">CLIENT BRIEF</span></div><div className="preview-rule"/><span className="eyebrow">PROJECT BRIEF · #{brief.id}</span><h2>What we’re making<br/><em>together.</em></h2><p className="preview-intro">A shared record of the project scope, backed by the words that started it.</p><div className="preview-section"><span className="eyebrow">CONFIRMED SCOPE</span>{activeItems.filter((item) => item.label === "CONFIRMED").map((item) => <div className="preview-requirement" key={item.id}><i><Icon name="check" size={12}/></i><span><b>{item.value}</b><small>{item.category.replaceAll("_", " ")}{item.source_quote ? ` · “${item.source_quote}”` : ""}</small></span></div>)}</div>{brief.questions.length > 0 && <div className="preview-section preview-open"><span className="eyebrow">STILL TO CLARIFY</span>{brief.questions.slice(0, 3).map((question) => <p key={question.id}>— {question.text}</p>)}</div>}<div className="preview-footer"><span>Generated with BriefReady</span><span>Evidence-backed · easy to update</span></div></div></section></div></div>;
  }

  const viewContent = { dashboard: renderDashboard, workspace: renderWorkspace, proof: renderProof, communication: renderCommunication, timeline: renderTimeline, export: renderExport }[view];
  return <div className="app-shell">
    <aside className={`app-sidebar ${mobileNavOpen ? "sidebar-open" : ""}`}><button className="brand-lockup" onClick={() => navTo("dashboard")}><span className="brand-icon">b<span>.</span></span><span><b>briefready</b><small>PROJECT CLARITY</small></span></button><div className="sidebar-label">WORKSPACE</div><nav className="primary-nav" aria-label="Main navigation">{VIEWS.map((item) => <button key={item.id} aria-label={item.label} title={item.label} className={`nav-item ${view === item.id ? "nav-active" : ""}`} onClick={() => navTo(item.id)}><Icon name={item.icon} size={18}/><span>{item.label}</span>{item.id === "communication" && brief?.questions.length > 0 && <i className="nav-counter">{brief.questions.length}</i>}{view === item.id && <b className="nav-indicator"/>}</button>)}</nav><div className="sidebar-spacer"/><div className="sidebar-project"><div className="project-avatar">{brief ? `#${brief.id}` : "✳"}</div><div className="sidebar-project-copy"><small>ACTIVE PROJECT</small><b>{brief ? `Brief #${brief.id}` : "No brief selected"}</b></div><span className={brief ? "connection-dot" : "connection-dot quiet-dot"}/></div><div className="sidebar-footer"><span className="footer-mark">✳</span><span>Build with clarity.<br/><b>Deliver with confidence.</b></span></div></aside>
    {mobileNavOpen && <button className="mobile-backdrop" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)}/>}
    <div className="main-shell"><header className="topbar"><button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}><span/><span/><span/></button><div className="breadcrumb"><span>BriefReady</span><i>/</i><b>{currentView.label}</b></div><div className="topbar-right"><span className="system-status"><i/> Local workspace</span>{brief && <button className="top-export" onClick={() => navTo("export")}><Icon name="download" size={15}/> Export</button>}<span className="user-avatar">BR</span></div></header>
      <main className="main-content">{error && <div className="global-alert" role="alert"><span className="alert-mark">!</span><span>{error}</span>{conflictBriefId && <button className="button button-alert" onClick={() => loadBriefById(conflictBriefId, { preserveReply: true })}>Reload latest · keep reply</button>}<button className="alert-close" aria-label="Dismiss alert" onClick={() => setError("")}>×</button></div>}{notice && <div className="global-notice" role="status"><Icon name="check" size={15}/>{notice}<button aria-label="Dismiss notice" onClick={() => setNotice("")}>×</button></div>}{brief?.extraction_mode === "demo" && <div className="demo-alert">Demo extractor is active. Results are limited without Gemini configuration.</div>}<div key={view} className="view-transition">{viewContent()}</div><footer className="page-footer"><span>BriefReady <i>·</i> Evidence-backed project clarity</span><span>Thoughtful work starts with a clear brief.</span></footer></main></div>
  </div>;
}

function EmptyView({ title, description, action }) {
  return <section className="empty-view"><div className="empty-visual"><span className="empty-orbit orbit-one"/><span className="empty-orbit orbit-two"/><Icon name="spark" size={31}/></div><span className="eyebrow">YOUR PROJECT SPACE</span><h1>{title}</h1><p>{description}</p><button className="button button-primary" onClick={action}>Go to project workspace <Icon name="arrow" size={16}/></button></section>;
}
