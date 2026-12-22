import React, { useState } from "react";
import { Bot, Cpu, Send, Sparkles, Wrench } from "lucide-react";
import { sendAgentChat } from "../services/api";
import type { LanguageCode } from "../types/growGuardian";

interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  engineMode?: string;
  toolsUsed?: string[];
}

const QUICK_PROMPTS = [
  "Which vegetable should I grow in Mandya?",
  "Should I irrigate my crop right now?",
  "Compare vegetable profitability for my soil conditions",
  "Which vegetables have the highest and lowest market prices?",
  "What are live Tomato prices in Karnataka?",
  "Show 21-day farm dataset statistics",
];

interface AgriculturalAssistantViewProps {
  language: LanguageCode;
}

export default function AgriculturalAssistantView({ language }: AgriculturalAssistantViewProps) {
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      role: "assistant",
      content:
        "Hello! I am Grow Guardian AI (powered by Ollama tool orchestration + live Karnataka Mandi API + live ESP32 field telemetry). Ask me what to grow, when to irrigate, or compare live vegetable market rates.",
      engineMode: "ready",
      toolsUsed: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const handleSend = async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text || sending) return;
    if (!overrideText) setInput("");

    const userTurn: ChatTurn = { role: "user", content: text };
    const nextHistory = [...messages, userTurn];
    setMessages(nextHistory);
    setSending(true);

    try {
      const res = await sendAgentChat({
        message: text,
        language,
        history: nextHistory.slice(-6).map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.reply,
          engineMode: res.engine_mode,
          toolsUsed: res.tools_used || [],
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Unable to reach the Grow Guardian AI backend endpoint (`/api/agent/chat`).",
          engineMode: "error",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="gg-card flex h-[74vh] min-h-[520px] flex-col overflow-hidden">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E9E8DC] bg-[#0B3022] px-5 py-4 text-white">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#A6D65A] text-[#0B3022]">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-extrabold">Agricultural AI Assistant (Grow Guardian Agent)</h2>
            <p className="text-xs text-emerald-200/80">
              Ollama Tool-Calling Agent &bull; Reads ESP32 Sensors, ML Suitability &amp; Live Mandi API
            </p>
          </div>
        </div>
        <span className="gg-badge border border-white/20 bg-white/10 text-[#A6D65A]">
          <Sparkles className="h-3.5 w-3.5" />
          Zero Fabricated Prices
        </span>
      </header>

      {/* Quick Prompts Bar */}
      <div className="flex flex-wrap gap-2 border-b border-[#E9E8DC] bg-[#F7F8F5] px-4 py-2.5">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => handleSend(q)}
            className="rounded-full border border-[#E9E8DC] bg-white px-3 py-1 text-xs font-semibold text-[#0B3022] transition-colors hover:border-[#276B4E] hover:bg-[#EAF3EC]"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Chat Thread */}
      <div className="flex-1 space-y-3 overflow-y-auto p-5">
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                m.role === "user"
                  ? "bg-[#276B4E] text-white"
                  : "border border-[#E9E8DC] bg-[#F7F8F5] text-[#17251D]"
              }`}
            >
              <p className="whitespace-pre-wrap">{m.content}</p>
              {m.role === "assistant" && (m.engineMode || (m.toolsUsed && m.toolsUsed.length > 0)) && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-[#E9E8DC] pt-2 text-[10px]">
                  {m.engineMode && (
                    <span className="gg-badge bg-[#EAF3EC] text-[#0B3022] uppercase">
                      <Cpu className="h-3 w-3" />
                      {m.engineMode}
                    </span>
                  )}
                  {(m.toolsUsed || []).map((t) => (
                    <span key={t} className="gg-badge border border-[#E9E8DC] bg-white text-[#77857B]">
                      <Wrench className="h-2.5 w-2.5 text-[#276B4E]" />
                      {t}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        {sending && (
          <div className="flex justify-start">
            <div className="rounded-2xl border border-[#E9E8DC] bg-[#F7F8F5] px-4 py-2.5 text-xs italic text-[#77857B]">
              Running backend tools (sensors, Mandi prices, suitability ML) &amp; composing answer...
            </div>
          </div>
        )}
      </div>

      {/* Input Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSend();
        }}
        className="flex items-center gap-2 border-t border-[#E9E8DC] bg-white p-3.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask e.g. 'Which vegetable should I grow in Mandya?'"
          className="flex-1 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-4 py-2.5 text-sm text-[#17251D] outline-none focus:border-[#276B4E] focus:bg-white"
        />
        <button
          type="submit"
          disabled={sending}
          className="gg-btn-primary inline-flex items-center gap-1.5 px-5 py-2.5 text-sm disabled:opacity-60"
        >
          <Send className="h-4 w-4" />
          Ask AI
        </button>
      </form>
    </section>
  );
}
