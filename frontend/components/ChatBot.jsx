"use client";

import { useState, useRef, useEffect } from "react";
import {
  Send,
  Loader,
  AlertCircle,
  CheckCircle2,
  LayoutDashboard,
  MessageSquare,
  ShieldAlert,
  Users,
  Clock,
  TrendingUp,
  RefreshCw,
  ChevronDown,
  ChevronRight,
} from "lucide-react";

// ---------------------------------------------------------------------------
// Severity badge component
// ---------------------------------------------------------------------------
function SeverityBadge({ severity }) {
  const styles = {
    CRITICAL: "bg-red-100 text-red-700 border border-red-200",
    HIGH: "bg-orange-100 text-orange-700 border border-orange-200",
    MEDIUM: "bg-yellow-100 text-yellow-700 border border-yellow-200",
    LOW: "bg-blue-100 text-blue-700 border border-blue-200",
  };
  return (
    <span
      className={`text-[10px] font-bold uppercase tracking-widest px-2 py-0.5 rounded-full ${
        styles[severity] || "bg-gray-100 text-gray-600"
      }`}
    >
      {severity}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Issue type icon
// ---------------------------------------------------------------------------
function IssueIcon({ type }) {
  const icons = {
    SLA_BREACH: <ShieldAlert className="w-4 h-4 text-red-500" />,
    SLA_RISK: <Clock className="w-4 h-4 text-orange-500" />,
    HIGH_PRIORITY_TICKETS: <AlertCircle className="w-4 h-4 text-orange-500" />,
    REPEATED_COMPLAINTS: <Users className="w-4 h-4 text-yellow-600" />,
    MULTI_CUSTOMER_ISSUE: <TrendingUp className="w-4 h-4 text-yellow-600" />,
    CARRIER_DELAY_PATTERN: <TrendingUp className="w-4 h-4 text-yellow-600" />,
  };
  return icons[type] || <AlertCircle className="w-4 h-4 text-gray-500" />;
}

// ---------------------------------------------------------------------------
// Individual Issue Card
// ---------------------------------------------------------------------------
function IssueCard({ issue }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      {/* Card Header */}
      <button
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-start gap-3 p-4 text-left hover:bg-gray-50 transition-colors"
      >
        <div className="mt-0.5 shrink-0">
          <IssueIcon type={issue.type} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <SeverityBadge severity={issue.severity} />
            <span className="text-[10px] font-mono text-gray-400 uppercase tracking-wider">
              {issue.type}
            </span>
          </div>
          <p className="font-semibold text-sm text-gray-800 mt-1 leading-snug">
            {issue.title}
          </p>
          <p className="text-xs text-gray-500 mt-0.5 line-clamp-2">
            {issue.description}
          </p>
        </div>
        <div className="shrink-0 text-gray-400 mt-1">
          {expanded ? (
            <ChevronDown className="w-4 h-4" />
          ) : (
            <ChevronRight className="w-4 h-4" />
          )}
        </div>
      </button>

      {/* Expandable Details */}
      {expanded && (
        <div className="border-t border-gray-100 px-4 pb-4 pt-3 space-y-3 bg-gray-50/50">
          {/* Affected Accounts */}
          {issue.affected_accounts?.length > 0 && (
            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400 mb-1">
                Affected Customer(s)
              </p>
              <div className="flex flex-wrap gap-1.5">
                {issue.affected_accounts.map((acc) => (
                  <span
                    key={acc}
                    className="bg-blue-50 text-blue-700 border border-blue-200 text-xs font-mono px-2 py-0.5 rounded"
                  >
                    {acc}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Related Tickets */}
          {issue.affected_tickets?.length > 0 && (
            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400 mb-1">
                Related Tickets
              </p>
              <div className="flex flex-wrap gap-1.5">
                {issue.affected_tickets.map((tkt) => (
                  <span
                    key={tkt}
                    className="bg-gray-100 text-gray-700 text-xs font-mono px-2 py-0.5 rounded border border-gray-200"
                  >
                    {tkt}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Evidence */}
          {issue.evidence?.length > 0 && (
            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400 mb-1">
                Reason for Detection
              </p>
              <ul className="space-y-0.5">
                {issue.evidence.map((ev, i) => (
                  <li
                    key={i}
                    className="text-xs text-gray-600 font-mono bg-white border border-gray-100 px-2 py-1 rounded"
                  >
                    • {ev}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Recommended Action */}
          <div className="bg-blue-50 border border-blue-100 rounded-lg px-3 py-2.5">
            <p className="text-[10px] font-bold uppercase tracking-wider text-blue-500 mb-0.5">
              Recommended Action
            </p>
            <p className="text-xs text-blue-800">{issue.recommended_action}</p>
          </div>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Issues Dashboard Panel
// ---------------------------------------------------------------------------
function IssuesDashboard({ backendUrl }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchIssues = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/issues`, {
        headers: {
          "x-user-id": "support-internal",
          "x-user-role": "internal_support",
        },
      });
      if (!res.ok) {
        throw new Error(`Server returned ${res.status}: ${res.statusText}`);
      }
      setData(await res.json());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchIssues();
  }, []);

  const severityOrder = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };
  const sortedIssues = data?.issues
    ? [...data.issues].sort(
        (a, b) =>
          (severityOrder[a.severity] ?? 9) - (severityOrder[b.severity] ?? 9)
      )
    : [];

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-4">
      {/* Dashboard Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-gray-800">
            Proactive Issue Detection
          </h2>
          <p className="text-xs text-gray-500 mt-0.5">
            Internal operations view — powered by ParcelPilot dataset
          </p>
        </div>
        <button
          onClick={fetchIssues}
          disabled={loading}
          className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-blue-600 border border-gray-200 hover:border-blue-300 rounded-lg px-3 py-2 transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Summary Badges */}
      {data && (
        <div className="grid grid-cols-4 gap-3">
          {[
            { label: "Critical", value: data.severity_counts?.CRITICAL ?? 0, cls: "border-red-200 bg-red-50 text-red-700" },
            { label: "High", value: data.severity_counts?.HIGH ?? 0, cls: "border-orange-200 bg-orange-50 text-orange-700" },
            { label: "Medium", value: data.severity_counts?.MEDIUM ?? 0, cls: "border-yellow-200 bg-yellow-50 text-yellow-700" },
            { label: "Total Issues", value: data.total_issues ?? 0, cls: "border-gray-200 bg-gray-50 text-gray-700" },
          ].map(({ label, value, cls }) => (
            <div
              key={label}
              className={`rounded-lg border px-3 py-2.5 text-center ${cls}`}
            >
              <p className="text-2xl font-bold">{value}</p>
              <p className="text-[10px] uppercase tracking-wider font-semibold mt-0.5 opacity-80">
                {label}
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Snapshot metadata */}
      {data && (
        <p className="text-[10px] text-gray-400 font-mono">
          Dataset snapshot: {data.generated_at} · Open tickets: {data.total_open_tickets} · Orders: {data.total_orders}
        </p>
      )}

      {/* Loading */}
      {loading && (
        <div className="flex items-center gap-2 text-gray-400 py-8 justify-center">
          <Loader className="w-5 h-5 animate-spin text-blue-500" />
          <span className="text-sm">Scanning dataset for issues…</span>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="flex items-start gap-3 bg-red-50 border border-red-200 text-red-700 p-4 rounded-xl">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold text-sm">Failed to load issues</p>
            <p className="text-xs mt-0.5">{error}</p>
          </div>
        </div>
      )}

      {/* No issues */}
      {!loading && !error && data && sortedIssues.length === 0 && (
        <div className="flex flex-col items-center justify-center py-16 text-gray-400">
          <CheckCircle2 className="w-12 h-12 text-green-400 mb-3" />
          <p className="font-semibold text-gray-600">No issues detected</p>
          <p className="text-xs mt-1">All tickets and orders are within normal parameters.</p>
        </div>
      )}

      {/* Issue Cards */}
      {!loading && sortedIssues.length > 0 && (
        <div className="space-y-3">
          {sortedIssues.map((issue, idx) => (
            <IssueCard key={`${issue.type}-${idx}`} issue={issue} />
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main ChatBot component
// ---------------------------------------------------------------------------
export default function ChatBot() {
  const [messages, setMessages] = useState([
    {
      sender: "agent",
      text: "Hello! I am your ParcelPilot Support Copilot. How can I help you today?",
      timestamp: "",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Sidebar Controls
  const [accountId, setAccountId] = useState("ACCT-001");
  const [role, setRole] = useState("customer");
  const [conversationId, setConversationId] = useState("");

  // Active tab: "chat" | "issues"
  const [activeTab, setActiveTab] = useState("chat");

  // Two-Phase Confirmation Dialog State
  const [pendingAction, setPendingAction] = useState(null);

  const messagesEndRef = useRef(null);

  const backendUrl =
    process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

  const isInternalSupport = role === "internal_support";

  // Generate conversation ID only client-side to prevent hydration mismatch
  useEffect(() => {
    setConversationId(Math.random().toString(36).substring(7));
    setMessages((prev) => [
      {
        ...prev[0],
        timestamp: new Date().toLocaleTimeString(),
      },
      ...prev.slice(1),
    ]);
  }, []);

  // When role changes away from internal_support, switch back to chat tab
  useEffect(() => {
    if (!isInternalSupport && activeTab === "issues") {
      setActiveTab("chat");
    }
  }, [role, isInternalSupport, activeTab]);

  // Auto-scroll to bottom of chat
  useEffect(() => {
    if (activeTab === "chat") {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, loading, activeTab]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

    const userMessageText = input;
    setInput("");
    setError(null);

    // Append user message
    setMessages((prev) => [
      ...prev,
      {
        sender: "user",
        text: userMessageText,
        timestamp: new Date().toLocaleTimeString(),
      },
    ]);

    setLoading(true);

    try {
      // Build conversation history format for API
      const conversationHistory = messages.map((m) => ({
        role: m.sender === "user" ? "user" : "assistant",
        content: m.text,
      }));

      const res = await fetch(`${backendUrl}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "x-user-id": `web-user-${accountId}`,
          "x-user-role": role,
          "x-account-id": accountId,
        },
        body: JSON.stringify({
          message: userMessageText,
          conversation_history: conversationHistory,
        }),
      });

      if (!res.ok) {
        throw new Error(`Failed to send message: ${res.statusText}`);
      }

      const data = await res.json();

      setMessages((prev) => [
        ...prev,
        {
          sender: "agent",
          text: data.answer,
          timestamp: new Date().toLocaleTimeString(),
          toolsUsed: data.tools_used || [],
          sources: data.sources || [],
          confidence: data.confidence,
        },
      ]);

      // Handle preparation state change actions requiring confirmation
      if (data.pending_action) {
        setPendingAction(data.pending_action);
      }
    } catch (err) {
      setError(err.message || "Something went wrong.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleActionConfirm = async (confirmed) => {
    if (!pendingAction) return;
    setLoading(true);
    setError(null);

    try {
      const res = await fetch(`${backendUrl}/actions/confirm`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "x-user-id": `web-user-${accountId}`,
          "x-user-role": role,
          "x-account-id": accountId,
        },
        body: JSON.stringify({
          pending_action: pendingAction,
          confirmed: confirmed,
        }),
      });

      if (!res.ok) {
        throw new Error("Action confirmation failed.");
      }

      const result = await res.json();

      setMessages((prev) => [
        ...prev,
        {
          sender: "agent",
          text:
            result.message ||
            (confirmed ? "Action executed successfully!" : "Action cancelled."),
          timestamp: new Date().toLocaleTimeString(),
          isResultNotification: true,
        },
      ]);

      setPendingAction(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  // Confidence badge
  const confidenceBadge = (confidence) => {
    const map = {
      HIGH: "bg-green-50 text-green-700 border-green-200",
      MEDIUM: "bg-yellow-50 text-yellow-700 border-yellow-200",
      UNCERTAIN: "bg-red-50 text-red-700 border-red-200",
    };
    return map[confidence] || "bg-gray-50 text-gray-600 border-gray-200";
  };

  return (
    <div className="flex h-screen w-screen bg-gray-50 text-gray-900">
      {/* ------------------------------------------------------------------ */}
      {/* Sidebar Control Panel */}
      {/* ------------------------------------------------------------------ */}
      <aside className="w-72 bg-gray-900 text-white p-6 flex flex-col justify-between border-r border-gray-800 shrink-0">
        <div>
          {/* Logo */}
          <div className="flex items-center space-x-2 mb-8">
            <span className="text-xl font-bold tracking-wider text-blue-400">
              PARCELPILOT
            </span>
            <span className="bg-blue-500/20 text-blue-400 text-xs px-2 py-0.5 rounded font-mono">
              COPILOT
            </span>
          </div>

          {/* Navigation Tabs */}
          <nav className="flex gap-2 mb-6">
            <button
              onClick={() => setActiveTab("chat")}
              className={`flex items-center gap-1.5 flex-1 justify-center py-2 px-3 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === "chat"
                  ? "bg-blue-600 text-white"
                  : "text-gray-400 hover:text-white hover:bg-gray-800"
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              Chat
            </button>
            {isInternalSupport && (
              <button
                onClick={() => setActiveTab("issues")}
                className={`flex items-center gap-1.5 flex-1 justify-center py-2 px-3 rounded-lg text-xs font-semibold transition-colors ${
                  activeTab === "issues"
                    ? "bg-orange-600 text-white"
                    : "text-gray-400 hover:text-white hover:bg-gray-800"
                }`}
              >
                <LayoutDashboard className="w-3.5 h-3.5" />
                Issues
              </button>
            )}
          </nav>

          {/* Controls */}
          <div className="space-y-5">
            <div>
              <label className="block text-xs uppercase tracking-wider text-gray-400 font-bold mb-2">
                Active Account Context
              </label>
              <select
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="w-full bg-gray-800 text-white rounded border border-gray-700 p-2.5 outline-none focus:border-blue-500 transition-colors text-sm"
              >
                <option value="ACCT-001">ACCT-001 (Northstar)</option>
                <option value="ACCT-002">ACCT-002 (LumenWorks)</option>
                <option value="ACCT-003">ACCT-003 (Regular Customer)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs uppercase tracking-wider text-gray-400 font-bold mb-2">
                User Role Context
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full bg-gray-800 text-white rounded border border-gray-700 p-2.5 outline-none focus:border-blue-500 transition-colors text-sm"
              >
                <option value="customer">Customer User</option>
                <option value="internal_support">Internal Support Agent</option>
              </select>
            </div>

            {isInternalSupport && (
              <div className="bg-orange-900/30 border border-orange-800/50 rounded-lg px-3 py-2.5">
                <p className="text-[10px] text-orange-300 font-semibold uppercase tracking-wider mb-1">
                  Internal Access Enabled
                </p>
                <p className="text-[10px] text-orange-400 leading-relaxed">
                  Issues Dashboard is now available. Switch to the Issues tab to
                  view proactive detections.
                </p>
              </div>
            )}
          </div>
        </div>

        <div className="border-t border-gray-800 pt-4 text-xs text-gray-500 font-mono">
          <p>Conv ID: {conversationId}</p>
          <p>API: {backendUrl}</p>
        </div>
      </aside>

      {/* ------------------------------------------------------------------ */}
      {/* Main Panel */}
      {/* ------------------------------------------------------------------ */}
      <div className="flex-1 flex flex-col h-full min-w-0">
        {/* Header Bar */}
        <header
          className={`text-white h-16 flex items-center justify-between px-8 shadow-sm shrink-0 ${
            activeTab === "issues" ? "bg-orange-600" : "bg-blue-600"
          }`}
        >
          <div className="flex items-center space-x-3">
            {activeTab === "issues" ? (
              <LayoutDashboard className="w-5 h-5" />
            ) : (
              <MessageSquare className="w-5 h-5" />
            )}
            <h1 className="font-semibold text-lg">
              {activeTab === "issues"
                ? "Issues Dashboard — Internal Support"
                : "AI Support Agent"}
            </h1>
          </div>
          <div
            className={`flex items-center space-x-4 text-sm font-mono px-4 py-1.5 rounded-full ${
              activeTab === "issues"
                ? "text-orange-100 bg-orange-700/50"
                : "text-blue-100 bg-blue-700/50"
            }`}
          >
            <span>
              Role: <strong className="text-white">{role}</strong>
            </span>
            <span>
              Account: <strong className="text-white">{accountId}</strong>
            </span>
          </div>
        </header>

        {/* ---------------------------------------------------------------- */}
        {/* Issues Dashboard Tab */}
        {/* ---------------------------------------------------------------- */}
        {activeTab === "issues" && isInternalSupport && (
          <IssuesDashboard backendUrl={backendUrl} />
        )}

        {/* ---------------------------------------------------------------- */}
        {/* Chat Tab */}
        {/* ---------------------------------------------------------------- */}
        {activeTab === "chat" && (
          <>
            {/* Message Thread */}
            <div className="flex-1 overflow-y-auto p-8 space-y-6">
              {messages.map((msg, index) => (
                <div
                  key={index}
                  className={`flex flex-col ${
                    msg.sender === "user" ? "items-end" : "items-start"
                  }`}
                >
                  <div
                    className={`max-w-2xl rounded-2xl px-5 py-3.5 shadow-sm leading-relaxed ${
                      msg.sender === "user"
                        ? "bg-blue-600 text-white rounded-tr-none"
                        : "bg-white text-gray-800 border border-gray-200/80 rounded-tl-none"
                    }`}
                  >
                    {/* Answer body */}
                    <p className="whitespace-pre-wrap text-sm">{msg.text}</p>

                    {/* Confidence badge */}
                    {msg.confidence && (
                      <div className="mt-2.5 flex items-center gap-2">
                        <span
                          className={`text-[10px] font-bold uppercase tracking-widest px-2 py-0.5 rounded-full border ${confidenceBadge(
                            msg.confidence
                          )}`}
                        >
                          Confidence: {msg.confidence}
                        </span>
                      </div>
                    )}

                    {/* Tools Used block */}
                    {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                      <div className="mt-3.5 pt-3 border-t border-gray-100 text-xs text-gray-500">
                        <p className="font-semibold mb-1 uppercase tracking-wider text-[10px] text-gray-400">
                          Tools executed by Agent:
                        </p>
                        <div className="flex flex-wrap gap-1.5 mt-1">
                          {msg.toolsUsed.map((tool, tIdx) => {
                            let icon = "⚙️";
                            if (tool.name === "search_documents") icon = "📄";
                            if (tool.name.startsWith("get_")) icon = "📊";
                            if (tool.name === "prepare_escalation") icon = "⬆️";
                            if (tool.name === "update_ticket_status") icon = "✏️";
                            return (
                              <span
                                key={tIdx}
                                className="bg-gray-100/80 border border-gray-200/50 rounded px-2 py-0.5 text-gray-700 font-mono inline-flex items-center gap-1"
                              >
                                <span>{icon}</span> {tool.name}
                              </span>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Sources references */}
                    {msg.sources && msg.sources.length > 0 && (
                      <div className="mt-2.5 pt-2 border-t border-gray-100 text-xs text-gray-500">
                        <p className="font-semibold mb-1 uppercase tracking-wider text-[10px] text-gray-400">
                          Sourced citations:
                        </p>
                        <div className="flex flex-wrap gap-1 mt-1 font-mono">
                          {msg.sources.map((src, sIdx) => (
                            <span key={sIdx} className="text-gray-600 block">
                              {src}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Timestamp label */}
                  <span className="text-[10px] text-gray-400 font-mono mt-1 px-1">
                    {msg.timestamp}
                  </span>
                </div>
              ))}

              {/* Loading spinner */}
              {loading && (
                <div className="flex items-center space-x-2 text-gray-400 px-1">
                  <Loader className="w-4 h-4 animate-spin text-blue-500" />
                  <span className="text-sm font-mono">Agent reasoning…</span>
                </div>
              )}

              {/* Error Banner */}
              {error && (
                <div className="flex items-start space-x-2.5 bg-red-50 border border-red-200 text-red-700 p-4 rounded-xl max-w-2xl">
                  <AlertCircle className="w-5 h-5 shrink-0" />
                  <div>
                    <h4 className="font-semibold text-sm">Execution Error</h4>
                    <p className="text-sm mt-0.5">{error}</p>
                  </div>
                </div>
              )}

              {/* Two-phase confirm notification */}
              {pendingAction && (
                <div className="bg-amber-50 border border-amber-200/80 text-amber-900 p-5 rounded-2xl max-w-2xl shadow-md space-y-4">
                  <div className="flex items-start space-x-3">
                    <AlertCircle className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" />
                    <div className="space-y-1">
                      <h3 className="font-semibold text-sm uppercase tracking-wider text-amber-800">
                        Action requires manual approval
                      </h3>
                      <p className="text-sm whitespace-pre-wrap">
                        {pendingAction.confirmation_message}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center space-x-3 pl-9">
                    <button
                      onClick={() => handleActionConfirm(true)}
                      disabled={loading}
                      className="bg-amber-600 hover:bg-amber-700 text-white font-medium text-sm px-4 py-2 rounded-lg shadow-sm transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-4 h-4" /> Confirm Action
                    </button>
                    <button
                      onClick={() => handleActionConfirm(false)}
                      disabled={loading}
                      className="bg-transparent hover:bg-amber-100 text-amber-700 font-semibold text-sm px-4 py-2 rounded-lg transition-colors border border-amber-300 disabled:opacity-50"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            {/* Input box */}
            <form
              onSubmit={handleSend}
              className="p-6 border-t border-gray-200 bg-white shrink-0"
            >
              <div className="flex items-center space-x-3 max-w-4xl mx-auto">
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask a support question, look up orders or request escalation…"
                  disabled={loading || !!pendingAction}
                  className="flex-1 bg-gray-100 border border-gray-200 rounded-xl px-4 py-3.5 outline-none focus:bg-white focus:border-blue-500 transition-all disabled:opacity-50 text-sm"
                />
                <button
                  type="submit"
                  disabled={loading || !input.trim() || !!pendingAction}
                  className="bg-blue-600 hover:bg-blue-700 text-white p-3.5 rounded-xl shadow-md transition-colors disabled:opacity-50 shrink-0"
                >
                  <Send className="w-5 h-5" />
                </button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
