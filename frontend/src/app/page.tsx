"use client";

import { useEffect, useRef, useState } from "react";
import {
  BookMarked,
  Dices,
  Loader2,
  Moon,
  PanelLeft,
  RotateCcw,
  Send,
  Sun,
} from "lucide-react";

import { MessageBubble } from "@/components/MessageBubble";
import { SourcePanel } from "@/components/SourcePanel";
import { fetchGames, fetchHealth, streamChat, submitFeedback } from "@/lib/api";
import type {
  ChatMessage,
  GameInfo,
  HealthResponse,
  SourceItem,
  StreamStepEvent,
} from "@/lib/types";

const STARTER_CARDS = [
  {
    game: "Catan",
    suit: "◆",
    accent: "bg-amber-600 text-amber-50 dark:bg-amber-500/90 dark:text-[#1c1408]",
    question:
      "Trong Catan, tôi có thể xây đường xuyên qua khu định cư đối thủ không?",
  },
  {
    game: "Dominion",
    suit: "♣",
    accent: "bg-emerald-700 text-emerald-50 dark:bg-emerald-500/90 dark:text-[#071f17]",
    question:
      "In Dominion, can I play an Action card if I have no actions left?",
  },
  {
    game: "Pandemic",
    suit: "♥",
    accent: "bg-rose-700 text-rose-50 dark:bg-rose-500/90 dark:text-[#23090f]",
    question: "Trong Pandemic, khi nào thì đội người chơi bị thua?",
  },
  {
    game: "Splendor",
    suit: "♠",
    accent: "bg-indigo-700 text-indigo-50 dark:bg-indigo-400/90 dark:text-[#0d1028]",
    question:
      "In Splendor, can I reserve a card when I already have 3 reserved cards?",
  },
];

export default function HomePage() {
  const [games, setGames] = useState<GameInfo[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [isDark, setIsDark] = useState(false);

  const [selectedGame, setSelectedGame] = useState<string>("");
  const [editionId, setEditionId] = useState<string>("");
  const [expansionId, setExpansionId] = useState<string>("");
  const [language, setLanguage] = useState<"vi" | "en">("vi");
  const [rerank, setRerank] = useState(true);
  const [useRewrite, setUseRewrite] = useState(true);
  const [limit, setLimit] = useState(5);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [streamSteps, setStreamSteps] = useState<StreamStepEvent[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [activeSource, setActiveSource] = useState<SourceItem | null>(null);
  const [activeSourceLabel, setActiveSourceLabel] = useState<string>("");
  const [activeAllSources, setActiveAllSources] = useState<SourceItem[]>([]);
  const [sourcePanelOpen, setSourcePanelOpen] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setIsDark(document.documentElement.classList.contains("dark"));
  }, []);

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((err) => {
        setHealthError(
          err instanceof Error ? err.message : "API offline",
        );
      });

    fetchGames()
      .then(setGames)
      .catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading, streamSteps]);

  function toggleTheme() {
    const next = !isDark;
    setIsDark(next);
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("bg-theme", next ? "dark" : "light");
    } catch {}
  }

  async function handleSend(text?: string) {
    const question = (text ?? input).trim();
    if (!question || isLoading) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: question,
      createdAt: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    if (!text) setInput("");
    setStreamSteps([]);
    setIsLoading(true);

    try {
      const response = await streamChat(
        {
          question,
          session_id: sessionId,
          game_id: selectedGame || null,
          edition_id: editionId.trim() || null,
          expansion_id: expansionId.trim() || null,
          language,
          limit,
          rerank,
          use_rewrite: useRewrite,
        },
        {
          onStep: (step) => {
            setStreamSteps((prev) => {
              const idx = prev.findIndex((item) => item.step === step.step);
              if (idx === -1) return [...prev, step];
              const next = [...prev];
              next[idx] = step;
              return next;
            });
          },
        },
      );

      if (response.session_id) {
        setSessionId(response.session_id);
      }

      const assistantMsg: ChatMessage = {
        id: response.request_id,
        role: "assistant",
        content: response.answer.answer,
        createdAt: new Date().toISOString(),
        response,
        feedback: null,
      };
      setMessages((prev) => [...prev, assistantMsg]);

      if (response.sources.length > 0) {
        setActiveAllSources(response.sources);
        setActiveSource(response.sources[0]);
        setActiveSourceLabel(response.sources[0].source_id || "S1");
      }
    } catch (err) {
      const errorMsg: ChatMessage = {
        id: `e-${Date.now()}`,
        role: "assistant",
        content: "",
        createdAt: new Date().toISOString(),
        error:
          err instanceof Error ? err.message : "Đã xảy ra lỗi khi gọi API.",
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setIsLoading(false);
      setStreamSteps([]);
    }
  }

  async function handleFeedback(messageId: string, rating: "up" | "down") {
    const idx = messages.findIndex((m) => m.id === messageId);
    if (idx === -1) return;
    const msg = messages[idx];
    const prevUser = [...messages.slice(0, idx)]
      .reverse()
      .find((m) => m.role === "user");

    setMessages((prev) =>
      prev.map((item) =>
        item.id === messageId ? { ...item, feedback: rating } : item,
      ),
    );

    try {
      await submitFeedback({
        request_id: msg.response?.request_id,
        question: prevUser?.content || "",
        answer: msg.response?.answer.answer || msg.content,
        rating,
        game_id:
          (msg.response?.classification?.effective_game_id as string) ||
          selectedGame ||
          null,
      });
    } catch {}
  }

  function handleSelectSource(
    source: SourceItem,
    label: string,
    allSources: SourceItem[],
  ) {
    setActiveSource(source);
    setActiveSourceLabel(label);
    setActiveAllSources(allSources);
    setSourcePanelOpen(true);
  }

  const healthColor = healthError
    ? "bg-red-500"
    : health?.status === "ok"
      ? "bg-emerald-500"
      : "bg-amber-500";

  const activeGameName = selectedGame
    ? games.find((g) => g.game_id === selectedGame)?.game_name || selectedGame
    : "Tất cả game";

  return (
    <div className="bg-hex-table flex h-screen overflow-hidden text-[#241c13] dark:text-[#f1e9d8]">
      {sidebarOpen && (
        <aside className="flex w-68 shrink-0 flex-col border-r-2 border-[#cbb791] bg-[#fcf7ec]/95 backdrop-blur dark:border-[#2c4a3d] dark:bg-[#13241d]/95">
          <div className="flex items-center gap-3 border-b border-[#d7c6a5] px-4 py-3.5 dark:border-[#274237]">
            <div className="hex-tile flex h-10 w-10 shrink-0 items-center justify-center bg-gradient-to-br from-[#c49030] to-[#8a5d14] p-[2px]">
              <div className="hex-tile flex h-full w-full items-center justify-center bg-[#1c5e46] text-[#f8e7be] dark:bg-[#0e3225] dark:text-amber-300">
                <Dices className="h-4 w-4" />
              </div>
            </div>
            <h1 className="font-display text-lg font-bold tracking-tight text-[#241c13] dark:text-[#f4ecd9]">
              Rulebook Table
            </h1>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
            <div className="space-y-1.5">
              <label
                className="font-semibold uppercase tracking-widest text-[#6c5d47] dark:text-[#8ea99a]"
                htmlFor="game"
              >
                Game
              </label>
              <select
                id="game"
                value={selectedGame}
                onChange={(e) => setSelectedGame(e.target.value)}
                className="w-full rounded-xl border border-[#cbb791] bg-[#f4ecdb] px-3 py-2 text-xs font-medium text-[#241c13] outline-none transition focus:border-[#1c5e46] focus:bg-[#fcf7ec] dark:border-[#2f4f41] dark:bg-[#1a3127] dark:text-[#f1e9d8] dark:focus:border-amber-400 dark:focus:bg-[#0f1e18]"
              >
                <option value="">Tự động</option>
                {games.map((g) => (
                  <option key={g.game_id} value={g.game_id}>
                    {g.game_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1.5">
                <label
                  className="font-semibold uppercase tracking-widest text-[#6c5d47] dark:text-[#8ea99a]"
                  htmlFor="edition"
                >
                  Edition
                </label>
                <input
                  id="edition"
                  type="text"
                  value={editionId}
                  onChange={(e) => setEditionId(e.target.value)}
                  placeholder="5th"
                  className="w-full rounded-xl border border-[#cbb791] bg-[#f4ecdb] px-2.5 py-2 text-xs text-[#241c13] placeholder-[#9b8c73] outline-none transition focus:border-[#1c5e46] focus:bg-[#fcf7ec] dark:border-[#2f4f41] dark:bg-[#1a3127] dark:text-[#f1e9d8] dark:placeholder-[#627e70] dark:focus:border-amber-400 dark:focus:bg-[#0f1e18]"
                />
              </div>
              <div className="space-y-1.5">
                <label
                  className="font-semibold uppercase tracking-widest text-[#6c5d47] dark:text-[#8ea99a]"
                  htmlFor="expansion"
                >
                  Expansion
                </label>
                <input
                  id="expansion"
                  type="text"
                  value={expansionId}
                  onChange={(e) => setExpansionId(e.target.value)}
                  placeholder="Base"
                  className="w-full rounded-xl border border-[#cbb791] bg-[#f4ecdb] px-2.5 py-2 text-xs text-[#241c13] placeholder-[#9b8c73] outline-none transition focus:border-[#1c5e46] focus:bg-[#fcf7ec] dark:border-[#2f4f41] dark:bg-[#1a3127] dark:text-[#f1e9d8] dark:placeholder-[#627e70] dark:focus:border-amber-400 dark:focus:bg-[#0f1e18]"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <span className="block font-semibold uppercase tracking-widest text-[#6c5d47] dark:text-[#8ea99a]">
                Ngôn ngữ
              </span>
              <div className="grid grid-cols-2 gap-1 rounded-xl border border-[#cbb791] bg-[#efe5d1] p-1 dark:border-[#2f4f41] dark:bg-[#0f1e18]">
                {(["vi", "en"] as const).map((lang) => (
                  <button
                    key={lang}
                    type="button"
                    onClick={() => setLanguage(lang)}
                    className={`rounded-lg px-2 py-1.5 font-semibold transition ${
                      language === lang
                        ? "bg-[#1c5e46] text-[#fcf7ec] shadow-xs dark:bg-amber-500 dark:text-[#1b1407]"
                        : "text-[#5f503c] hover:bg-[#e5d8be] dark:text-[#98b0a3] dark:hover:bg-[#1a3127]"
                    }`}
                  >
                    {lang === "vi" ? "VI" : "EN"}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2.5 border-t border-[#d7c6a5] pt-4 dark:border-[#274237]">
              <label className="flex cursor-pointer items-center justify-between">
                <span className="font-medium text-[#3b3124] dark:text-[#dce5df]">
                  Rerank
                </span>
                <input
                  type="checkbox"
                  checked={rerank}
                  onChange={(e) => setRerank(e.target.checked)}
                  className="h-4 w-4 accent-[#1c5e46] dark:accent-amber-400"
                />
              </label>
              <label className="flex cursor-pointer items-center justify-between">
                <span className="font-medium text-[#3b3124] dark:text-[#dce5df]">
                  LLM Rewrite
                </span>
                <input
                  type="checkbox"
                  checked={useRewrite}
                  onChange={(e) => setUseRewrite(e.target.checked)}
                  className="h-4 w-4 accent-[#1c5e46] dark:accent-amber-400"
                />
              </label>
              <div className="space-y-1.5 pt-1">
                <div className="flex justify-between font-medium text-[#3b3124] dark:text-[#dce5df]">
                  <span>Top-K</span>
                  <span className="rounded-md bg-[#c49030]/20 px-1.5 py-0.5 text-[11px] font-bold text-[#7c5012] dark:bg-amber-500/20 dark:text-amber-300">
                    {limit}
                  </span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={10}
                  value={limit}
                  onChange={(e) => setLimit(Number(e.target.value))}
                  className="w-full accent-[#b4781f] dark:accent-amber-400"
                />
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 border-t border-[#d7c6a5] bg-[#f4ecdb]/90 px-4 py-3 text-[11px] dark:border-[#274237] dark:bg-[#0f1e18]/90">
            <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${healthColor}`} />
            <span className="truncate font-semibold text-[#3b3124] dark:text-[#d5e0da]">
              {healthError
                ? "Offline"
                : health?.status === "ok"
                  ? "Ready"
                  : "Degraded"}
            </span>
          </div>
        </aside>
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b-2 border-[#cbb791] bg-[#fcf7ec]/90 px-4 py-2.5 backdrop-blur dark:border-[#2c4a3d] dark:bg-[#13241d]/90">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              className="rounded-lg p-1.5 text-[#6c5d47] transition hover:bg-[#e5d8be] hover:text-[#241c13] dark:text-[#98b0a3] dark:hover:bg-[#1d352b] dark:hover:text-[#f1e9d8]"
              aria-label="Toggle sidebar"
            >
              <PanelLeft className="h-4 w-4" />
            </button>
            <span className="font-display text-sm font-semibold text-[#241c13] dark:text-[#f1e9d8]">
              {activeGameName}
            </span>
            {sessionId && (
              <span className="h-2 w-2 rounded-full bg-amber-500" title="Session active" />
            )}
          </div>

          <div className="flex items-center gap-2">
            {messages.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setMessages([]);
                  setSessionId(null);
                  setStreamSteps([]);
                  setActiveSource(null);
                  setActiveAllSources([]);
                  setSourcePanelOpen(false);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#cbb791] bg-[#f4ecdb] px-2.5 py-1.5 text-xs font-semibold text-[#4a3e2e] transition hover:bg-[#e5d8be] dark:border-[#2f4f41] dark:bg-[#1a3127] dark:text-[#d5e0da] dark:hover:bg-[#234134]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Ván mới
              </button>
            )}
            {activeAllSources.length > 0 && (
              <button
                type="button"
                onClick={() => setSourcePanelOpen((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#c49030] bg-[#f6e8c8] px-2.5 py-1.5 text-xs font-semibold text-[#6b440e] transition hover:bg-[#edd9aa] dark:border-amber-500/60 dark:bg-amber-950/60 dark:text-amber-200 dark:hover:bg-amber-900/60"
              >
                <BookMarked className="h-3.5 w-3.5" />
                {activeAllSources.length}
              </button>
            )}
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-[#cbb791] bg-[#f4ecdb] p-1.5 text-[#5a4a35] transition hover:bg-[#e5d8be] dark:border-[#2f4f41] dark:bg-[#1a3127] dark:text-amber-300 dark:hover:bg-[#234134]"
              aria-label={isDark ? "Light mode" : "Dark mode"}
            >
              {isDark ? (
                <Sun className="h-4 w-4" />
              ) : (
                <Moon className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.length === 0 ? (
              <div className="flex flex-col items-center py-14 text-center sm:py-20">
                <div className="hex-tile mb-5 flex h-20 w-20 items-center justify-center bg-gradient-to-br from-[#d4a23d] via-[#b4781f] to-[#7c5012] p-[3px] shadow-lg">
                  <div className="hex-tile flex h-full w-full items-center justify-center bg-gradient-to-br from-[#236f53] to-[#124231] text-[#faecc8] dark:from-[#164b37] dark:to-[#0b271c] dark:text-amber-300">
                    <Dices className="h-9 w-9" />
                  </div>
                </div>
                <h2 className="font-display text-3xl font-bold tracking-tight text-[#241c13] sm:text-4xl dark:text-[#f5eedc]">
                  Rulebook Table
                </h2>

                <div className="mt-10 grid w-full gap-3.5 text-left sm:grid-cols-2">
                  {STARTER_CARDS.map((card) => (
                    <button
                      key={card.question}
                      type="button"
                      onClick={() => handleSend(card.question)}
                      className="card-frame group flex flex-col gap-3 rounded-2xl border border-[#cbb791] bg-[#fcf7ec] p-4 transition duration-150 hover:-translate-y-1 hover:border-[#b4781f] dark:border-[#2f4f41] dark:bg-[#152820] dark:hover:border-amber-400/70"
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-bold tracking-wide shadow-xs ${card.accent}`}
                        >
                          <span>{card.suit}</span>
                          {card.game}
                        </span>
                        <span className="font-display text-sm text-[#b4781f]/50 transition group-hover:text-[#b4781f] dark:text-amber-400/40 dark:group-hover:text-amber-300">
                          {card.suit}
                        </span>
                      </div>
                      <span className="text-[13px] font-medium leading-relaxed text-[#2f261b] dark:text-[#e6dfcd]">
                        {card.question}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  onSelectSource={handleSelectSource}
                  onFeedback={handleFeedback}
                />
              ))
            )}

            {isLoading && (
              <div className="flex justify-start">
                <div className="card-frame w-full max-w-md space-y-2 rounded-2xl rounded-bl-sm border border-[#cbb791] bg-[#fcf7ec] px-4 py-3.5 text-xs dark:border-[#2f4f41] dark:bg-[#152820]">
                  {streamSteps.length === 0 ? (
                    <div className="inline-flex items-center gap-2 text-[#6c5d47] dark:text-[#98b0a3]">
                      <Loader2 className="h-4 w-4 animate-spin text-[#1c5e46] dark:text-amber-400" />
                      Đang xử lý...
                    </div>
                  ) : (
                    streamSteps.map((step) => (
                      <div
                        key={step.step}
                        className="flex items-center justify-between gap-2"
                      >
                        <span className="inline-flex items-center gap-2">
                          {step.status === "running" ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#b4781f] dark:text-amber-400" />
                          ) : (
                            <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-[#1c5e46]/15 text-[10px] font-bold text-[#1c5e46] dark:bg-emerald-500/20 dark:text-emerald-300">
                              ✓
                            </span>
                          )}
                          <span
                            className={
                              step.status === "running"
                                ? "font-semibold text-[#241c13] dark:text-[#f1e9d8]"
                                : "text-[#6c5d47] dark:text-[#98b0a3]"
                            }
                          >
                            {step.label}
                          </span>
                        </span>
                        <span className="shrink-0 text-[11px] text-[#8b7b63] dark:text-[#7f9c8d]">
                          {step.detail
                            ? step.detail
                            : step.elapsed_ms !== undefined
                              ? `${Math.round(step.elapsed_ms)} ms`
                              : ""}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <footer className="border-t-2 border-[#cbb791] bg-[#fcf7ec]/95 px-4 py-3 backdrop-blur dark:border-[#2c4a3d] dark:bg-[#13241d]/95">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="mx-auto flex max-w-3xl items-end gap-2.5"
          >
            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              placeholder="Hỏi luật..."
              className="max-h-36 min-h-[44px] flex-1 resize-none rounded-xl border border-[#cbb791] bg-[#f4ecdb] px-4 py-2.5 text-sm text-[#241c13] placeholder-[#8b7b63] outline-none transition focus:border-[#1c5e46] focus:bg-[#fcf7ec] dark:border-[#2f4f41] dark:bg-[#1a3127] dark:text-[#f1e9d8] dark:placeholder-[#719081] dark:focus:border-amber-400 dark:focus:bg-[#0f1e18]"
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-xl border border-[#9a6a19]/40 bg-[#1c5e46] text-[#fcf7ec] shadow-sm transition hover:bg-[#154a37] disabled:cursor-not-allowed disabled:border-transparent disabled:bg-[#c8bda6] dark:border-amber-500/40 dark:bg-amber-500 dark:text-[#1b1407] dark:hover:bg-amber-400 dark:disabled:bg-[#243d32] dark:disabled:text-[#6e8a7c]"
              aria-label="Gửi"
            >
              {isLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
            </button>
          </form>
        </footer>
      </main>

      {sourcePanelOpen && (
        <SourcePanel
          source={activeSource}
          sourceLabel={activeSourceLabel}
          allSources={activeAllSources}
          onSelect={(src, label) => {
            setActiveSource(src);
            setActiveSourceLabel(label);
          }}
          onClose={() => setSourcePanelOpen(false)}
        />
      )}
    </div>
  );
}
