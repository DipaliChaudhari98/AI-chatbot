"use client";

import { useState, useRef, useEffect } from "react";
import { Send, Loader, AlertCircle, CheckCircle2 } from "lucide-react";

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

  // Two-Phase Confirmation Dialog State
  const [pendingAction, setPendingAction] = useState(null);

  const messagesEndRef = useRef(null);

  const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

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

  // Auto-scroll to bottom of chat
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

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
          text: result.message || (confirmed ? "Action executed successfully!" : "Action cancelled."),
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

  return (
    <div className="flex h-screen w-screen bg-gray-50 text-gray-900">
      {/* Sidebar Control Panel */}
      <aside className="w-80 bg-gray-900 text-white p-6 flex flex-col justify-between border-r border-gray-800">
        <div>
          <div className="flex items-center space-x-2 mb-8">
            <span className="text-xl font-bold tracking-wider text-blue-400">PARCELPILOT</span>
            <span className="bg-blue-500/20 text-blue-400 text-xs px-2 py-0.5 rounded font-mono">COPILOT</span>
          </div>

          <nav className="space-y-6">
            <div>
              <label className="block text-xs uppercase tracking-wider text-gray-400 font-bold mb-2">
                Active Account context
              </label>
              <select
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="w-full bg-gray-800 text-white rounded border border-gray-700 p-2.5 outline-none focus:border-blue-500 transition-colors"
              >
                <option value="ACCT-001">ACCT-001 (Northstar)</option>
                <option value="ACCT-002">ACCT-002 (LumenWorks)</option>
                <option value="ACCT-003">ACCT-003 (Regular Customer)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs uppercase tracking-wider text-gray-400 font-bold mb-2">
                User Role context
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full bg-gray-800 text-white rounded border border-gray-700 p-2.5 outline-none focus:border-blue-500 transition-colors"
              >
                <option value="customer">Customer User</option>
                <option value="internal_support">Internal Support Agent</option>
              </select>
            </div>
          </nav>
        </div>

        <div className="border-t border-gray-800 pt-4 text-xs text-gray-500 font-mono">
          <p>Conv ID: {conversationId}</p>
          <p>API: {backendUrl}</p>
        </div>
      </aside>

      {/* Main Chat Panel */}
      <div className="flex-1 flex flex-col h-full relative">
        {/* Header Bar */}
        <header className="bg-blue-600 text-white h-16 flex items-center justify-between px-8 shadow-sm">
          <div className="flex items-center space-x-3">
            <h1 className="font-semibold text-lg">AI Support Agent</h1>
          </div>
          <div className="flex items-center space-x-4 text-sm font-mono text-blue-100 bg-blue-700/50 px-4 py-1.5 rounded-full">
            <span>Role: <strong className="text-white">{role}</strong></span>
            <span>Account: <strong className="text-white">{accountId}</strong></span>
          </div>
        </header>

        {/* Message Thread container */}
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
                <p className="whitespace-pre-wrap">{msg.text}</p>

                {/* Verification/Tools Used block */}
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
              <span className="text-sm font-mono">Agent reasoning...</span>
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

          {/* Two-phase confirm notification overlay card */}
          {pendingAction && (
            <div className="bg-amber-50 border border-amber-200/80 text-amber-900 p-5 rounded-2xl max-w-2xl shadow-md space-y-4 animate-fadeIn">
              <div className="flex items-start space-x-3">
                <AlertCircle className="w-6 h-6 text-amber-600 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <h3 className="font-semibold text-sm uppercase tracking-wider text-amber-800">
                    Action requires manual approval
                  </h3>
                  <p className="text-sm whitespace-pre-wrap">{pendingAction.confirmation_message}</p>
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
        <form onSubmit={handleSend} className="p-6 border-t border-gray-200 bg-white">
          <div className="flex items-center space-x-3 max-w-4xl mx-auto">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a support question, look up orders or request escalation..."
              disabled={loading || !!pendingAction}
              className="flex-1 bg-gray-100 border border-gray-200 rounded-xl px-4 py-3.5 outline-none focus:bg-white focus:border-blue-500 transition-all disabled:opacity-50"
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
      </div>
    </div>
  );
}
