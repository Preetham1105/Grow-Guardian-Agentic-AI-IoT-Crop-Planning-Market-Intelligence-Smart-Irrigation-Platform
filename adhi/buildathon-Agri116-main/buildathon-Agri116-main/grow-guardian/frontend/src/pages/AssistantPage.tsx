import { useState } from "react";
import { Bot, Send, Wrench } from "lucide-react";
import { api } from "../lib/api";

interface AssistantPageProps {
  ollamaOnline: boolean;
}

interface ChatItem {
  role: "user" | "assistant";
  content: string;
  meta?: string;
  tools?: string[];
}

const SAMPLE_PROMPTS = [
  "Which vegetable should I grow?",
  "What is today's tomato price?",
  "Which vegetable has the highest market price?",
  "Why is my soil moisture low?",
  "When should I turn ON irrigation?",
  "How much water does my selected crop need?",
  "How can I reduce water consumption?",
];

export function AssistantPage({ ollamaOnline }: AssistantPageProps) {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<ChatItem[]>([
    {
      role: "assistant",
      content:
        "Hello! I am Grow Guardian AI. I read your live farm sensors, Karnataka vegetable mandi prices, ML crop profitability predictions, and pump state via structured backend tools.",
    },
  ]);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setInput("");
    const next = [...messages, { role: "user" as const, content: trimmed }];
    setMessages(next);
    setBusy(true);
    try {
      const res = await api.chatAssistant({
        farm_id: "farm-mandya-01",
        message: trimmed,
        history: next.slice(-8).map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages([
        ...next,
        {
          role: "assistant",
          content: res.reply,
          meta: `${res.ollama_used ? `Ollama (${res.model})` : "Structured Tool Engine"} · ${res.ollama_status}`,
          tools: res.tools_invoked.map((t) => t.tool_name),
        },
      ]);
    } catch (err) {
      setMessages([
        ...next,
        {
          role: "assistant",
          content: err instanceof Error ? err.message : "Assistant request failed.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Bot className="h-5 w-5 text-emerald-700" /> AI Agricultural Assistant (Ollama + Structured Tools)
          </h1>
          <p className="text-xs text-slate-600">
            Status: {ollamaOnline ? "Connected to local Ollama server" : "Ollama offline — running deterministic tool lookup without inventing readings."}
          </p>
        </div>
      </div>

      <div className="gg-card p-5 flex flex-col h-[600px]">
        <div className="flex flex-wrap gap-1.5 pb-3 border-b border-emerald-100">
          {SAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => sendMessage(p)}
              className="text-[11px] px-2.5 py-1 rounded-full bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 cursor-pointer"
            >
              {p}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto space-y-3 py-4 pr-1">
          {messages.map((m, idx) => (
            <div key={idx} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 text-xs sm:text-sm whitespace-pre-line ${
                  m.role === "user"
                    ? "bg-emerald-700 text-white"
                    : "bg-emerald-50 border border-emerald-100 text-slate-800"
                }`}
              >
                {m.content}
              </div>
              {m.meta && <span className="text-[10px] text-slate-500 mt-1">{m.meta}</span>}
              {m.tools && m.tools.length > 0 && (
                <div className="flex flex-wrap gap-1 mt-1">
                  {m.tools.map((t, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-600"
                    >
                      <Wrench className="h-2.5 w-2.5" /> {t}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
          {busy && <p className="text-xs text-emerald-700">Querying farm sensors, prices & AI tools...</p>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="pt-3 border-t border-emerald-100 flex gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about suitable vegetables, today's market rates, irrigation, or water reduction..."
            className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-emerald-600 focus:outline-none"
          />
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-semibold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <Send className="h-4 w-4" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
}
