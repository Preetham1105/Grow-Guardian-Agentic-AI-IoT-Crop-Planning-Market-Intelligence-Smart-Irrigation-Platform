import { useEffect, useState } from "react";
import { Bot, Play, Send, Wrench } from "lucide-react";
import { api } from "../lib/api";
import type { AgentDecisionItem, AgentEvaluateResult, AgentToolTrace, Farm } from "../types/agri";

interface AgenticAssistantPageProps {
  farm: Farm;
  ollamaOnline: boolean;
}

interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  tools?: AgentToolTrace[];
  meta?: string;
}

const SUGGESTED_QUESTIONS = [
  "Which crop is suitable for my land?",
  "When should I irrigate?",
  "How much water does my crop need?",
  "What fertilizer should I use?",
  "Why is my soil moisture low?",
  "How can I reduce water consumption?",
];

export function AgenticAssistantPage({ farm, ollamaOnline }: AgenticAssistantPageProps) {
  const [evaluating, setEvaluating] = useState(false);
  const [latestEval, setLatestEval] = useState<AgentEvaluateResult | null>(null);
  const [decisions, setDecisions] = useState<AgentDecisionItem[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      role: "assistant",
      content:
        "Hello! I am your Agentic AI Farm Assistant. Ask me about suitable crops, irrigation timing, water needs, NPK fertilizers, or current field anomalies.",
    },
  ]);
  const [error, setError] = useState<string | null>(null);

  const loadDecisions = async () => {
    try {
      const rows = await api.getAgentDecisions(farm.id);
      setDecisions(rows);
    } catch {
      // ignore initial error
    }
  };

  useEffect(() => {
    loadDecisions();
  }, [farm.id]);

  const handleEvaluate = async () => {
    setEvaluating(true);
    setError(null);
    try {
      const res = await api.evaluateAgent(farm.id);
      setLatestEval(res);
      await loadDecisions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Agent evaluation failed.");
    } finally {
      setEvaluating(false);
    }
  };

  const sendChat = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || chatBusy) return;
    setChatInput("");
    setError(null);
    const nextHistory = [...messages, { role: "user" as const, content: trimmed }];
    setMessages(nextHistory);
    setChatBusy(true);
    try {
      const res = await api.chatAgent({
        farm_id: farm.id,
        message: trimmed,
        history: nextHistory.slice(-8).map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages([
        ...nextHistory,
        {
          role: "assistant",
          content: res.reply,
          tools: res.tools_invoked,
          meta: `${res.ollama_used ? `Ollama (${res.llm_model})` : "Structured Tool Diagnostics"} · ${res.ollama_status}`,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chat failed.");
    } finally {
      setChatBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Bot className="h-5 w-5 text-emerald-700" /> Agentic AI Decision Engine & Farmer Chatbot
          </h1>
          <p className="text-xs text-slate-600">
            Executes structured agricultural tools (sensors, weather, ML crop model, irrigation, fertilizer, anomalies)
            via {ollamaOnline ? "local Ollama tool-calling" : "deterministic tool pipeline (Ollama offline)"}.
          </p>
        </div>

        <button
          type="button"
          onClick={handleEvaluate}
          disabled={evaluating}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer disabled:opacity-60"
        >
          <Play className="h-3.5 w-3.5" />
          {evaluating ? "Running Autonomous Evaluation..." : "Run Autonomous Agent Cycle"}
        </button>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {/* Latest Autonomous Evaluation Result */}
      {latestEval && (
        <div className="agri-card p-5 space-y-4 border-emerald-300 bg-emerald-50/40">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-emerald-950">
              Latest Autonomous Decision #{latestEval.decision_id}
            </h2>
            <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-900 font-semibold">
              {latestEval.ollama_used ? `Ollama: ${latestEval.llm_model}` : `Tool Pipeline (${latestEval.ollama_status})`}
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl bg-white p-3 border border-emerald-100">
              <p className="text-slate-500">Recommended Crop</p>
              <p className="font-bold text-sm capitalize text-emerald-900">{latestEval.recommended_crop || "N/A"}</p>
            </div>
            <div className="rounded-xl bg-white p-3 border border-emerald-100">
              <p className="text-slate-500">Irrigation Plan</p>
              <p className="font-bold text-sm text-slate-900">
                {latestEval.irrigation_needed
                  ? `${latestEval.recommended_irrigation_minutes} min (${latestEval.estimated_water_liters} L)`
                  : "Not needed"}
              </p>
            </div>
            <div className="rounded-xl bg-white p-3 border border-emerald-100">
              <p className="text-slate-500">Anomaly Flag</p>
              <p className={`font-bold text-sm ${latestEval.anomaly_detected ? "text-amber-700" : "text-emerald-700"}`}>
                {latestEval.anomaly_detected ? "Alerts Active" : "Healthy"}
              </p>
            </div>
            <div className="rounded-xl bg-white p-3 border border-emerald-100">
              <p className="text-slate-500">Tools Invoked</p>
              <p className="font-bold text-sm text-slate-900">{latestEval.tools_invoked.length} tools</p>
            </div>
          </div>

          <p className="text-xs text-slate-800 whitespace-pre-line bg-white rounded-xl p-3.5 border border-emerald-100">
            {latestEval.summary_reasoning}
          </p>

          <div className="flex flex-wrap gap-1.5">
            {latestEval.tools_invoked.map((t, idx) => (
              <span
                key={`${t.tool_name}-${idx}`}
                className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-white border border-emerald-200 text-emerald-900"
              >
                <Wrench className="h-3 w-3" /> {t.tool_name}
              </span>
            ))}
          </div>
          <p className="text-[11px] font-medium text-amber-800">{latestEval.safety_note}</p>
        </div>
      )}

      {/* Chatbot + Decision Log */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="agri-card p-5 lg:col-span-2 flex flex-col h-[540px]">
          <div className="flex items-center justify-between pb-3 border-b border-emerald-100">
            <h2 className="font-semibold text-slate-900">Farmer AI Assistant Chatbot</h2>
            <span className="text-[11px] text-slate-500">Context: {farm.name}</span>
          </div>

          <div className="flex flex-wrap gap-1.5 py-2.5">
            {SUGGESTED_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendChat(q)}
                className="text-[11px] px-2.5 py-1 rounded-full bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 cursor-pointer"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto space-y-3 py-2 pr-1">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-xs sm:text-sm whitespace-pre-line ${
                    m.role === "user"
                      ? "bg-emerald-700 text-white"
                      : "bg-emerald-50 border border-emerald-100 text-slate-800"
                  }`}
                >
                  {m.content}
                </div>
                {m.meta && <span className="text-[10px] text-slate-400 mt-1">{m.meta}</span>}
                {m.tools && m.tools.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-1">
                    {m.tools.map((t, i) => (
                      <span
                        key={i}
                        className="text-[10px] px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-600"
                      >
                        tool: {t.tool_name}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {chatBusy && <p className="text-xs text-emerald-700">Agent is inspecting farm tools...</p>}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendChat(chatInput);
            }}
            className="pt-3 border-t border-emerald-100 flex gap-2"
          >
            <input
              type="text"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder="Ask about crop suitability, irrigation timing, fertilizer, or water savings..."
              className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2 text-sm focus:border-emerald-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={chatBusy}
              className="px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-semibold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Send className="h-4 w-4" /> Send
            </button>
          </form>
        </div>

        <div className="agri-card p-5 overflow-y-auto h-[540px] space-y-3">
          <h2 className="font-semibold text-slate-900">Autonomous Decision History</h2>
          {decisions.length === 0 ? (
            <p className="text-xs text-slate-500">No logged decisions yet.</p>
          ) : (
            decisions.map((d) => (
              <div key={d.id} className="rounded-xl border border-emerald-100 p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-emerald-900">#{d.id} · {d.trigger_mode}</span>
                  <span className="text-[10px] text-slate-400">
                    {new Date(d.created_at).toLocaleTimeString()}
                  </span>
                </div>
                <p className="text-slate-700 line-clamp-3">{d.summary_reasoning}</p>
                <p className="text-[11px] text-emerald-700 font-medium">
                  Crop: {d.recommended_crop || "N/A"} · Irrigate: {d.irrigation_needed ? "Yes" : "No"}
                </p>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
