"use client";

import { useEffect, useRef, useState } from "react";
import {
  Dices,
  Loader2,
  PanelLeft,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";

import { MessageBubble } from "@/components/MessageBubble";
import { SourcePanel } from "@/components/SourcePanel";
import { fetchGames, fetchHealth, sendChat, submitFeedback } from "@/lib/api";
import type {
  ChatMessage,
  GameInfo,
  HealthResponse,
  SourceItem,
} from "@/lib/types";

const STARTER_QUESTIONS = [
  "Trong Catan, tôi có thể xây đường xuyên qua khu định cư đối thủ không?",
  "In Dominion, can I play an Action card if I have no actions left?",
  "Trong Pandemic, khi nào thì đội người chơi bị thua?",
  "In Splendor, can I reserve a card when I already have 3 reserved cards?",
];

export default function HomePage() {
  const [games, setGames] = useState<GameInfo[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [selectedGame, setSelectedGame] = useState<string>("");
  const [editionId, setEditionId] = useState<string>("");
  const [expansionId, setExpansionId] = useState<string>("");
  const [language, setLanguage] = useState<"vi" | "en">("vi");
  const [rerank, setRerank] = useState(true);
  const [useRewrite, setUseRewrite] = useState(true);
  const [limit, setLimit] = useState(5);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [activeSource, setActiveSource] = useState<SourceItem | null>(null);
  const [activeSourceLabel, setActiveSourceLabel] = useState<string>("");
  const [activeAllSources, setActiveAllSources] = useState<SourceItem[]>([]);
  const [sourcePanelOpen, setSourcePanelOpen] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((err) => {
        setHealthError(
          err instanceof Error ? err.message : "Không kết nối được API",
        );
      });

    fetchGames()
      .then(setGames)
      .catch(() => {
        // Health pill will surface connectivity issues.
      });
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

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
    setIsLoading(true);

    try {
      const response = await sendChat({
        question,
        game_id: selectedGame || null,
        edition_id: editionId.trim() || null,
        expansion_id: expansionId.trim() || null,
        language,
        limit,
        rerank,
        use_rewrite: useRewrite,
      });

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
    } catch {
      // Non-blocking feedback logging.
    }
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

  return (
    <div className="flex h-screen overflow-hidden bg-[#f8f7f4] text-stone-800">
      {sidebarOpen && (
        <aside className="flex w-72 shrink-0 flex-col border-r border-stone-200 bg-white">
          <div className="flex items-center gap-2.5 border-b border-stone-200 px-4 py-3.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-600 text-white">
              <Dices className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-stone-900">
                Board Game Rules
              </h1>
              <p className="text-[11px] text-stone-500">
                RAG Assistant • {games.length || 50} games
              </p>
            </div>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
            <div className="space-y-1.5">
              <label className="font-medium text-stone-700" htmlFor="game">
                Board game
              </label>
              <select
                id="game"
                value={selectedGame}
                onChange={(e) => setSelectedGame(e.target.value)}
                className="w-full rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-2 text-xs text-stone-800 outline-none focus:border-amber-500 focus:bg-white"
              >
                <option value="">Tự động nhận diện</option>
                {games.map((g) => (
                  <option key={g.game_id} value={g.game_id}>
                    {g.game_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="font-medium text-stone-700" htmlFor="edition">
                Edition (tùy chọn)
              </label>
              <input
                id="edition"
                type="text"
                value={editionId}
                onChange={(e) => setEditionId(e.target.value)}
                placeholder="VD: 5th-edition"
                className="w-full rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-2 text-xs text-stone-800 outline-none focus:border-amber-500 focus:bg-white"
              />
            </div>

            <div className="space-y-1.5">
              <label className="font-medium text-stone-700" htmlFor="expansion">
                Expansion (tùy chọn)
              </label>
              <input
                id="expansion"
                type="text"
                value={expansionId}
                onChange={(e) => setExpansionId(e.target.value)}
                placeholder="Để trống = Base game"
                className="w-full rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-2 text-xs text-stone-800 outline-none focus:border-amber-500 focus:bg-white"
              />
            </div>

            <div className="space-y-1.5">
              <span className="block font-medium text-stone-700">
                Ngôn ngữ trả lời
              </span>
              <div className="grid grid-cols-2 gap-1.5">
                {(["vi", "en"] as const).map((lang) => (
                  <button
                    key={lang}
                    type="button"
                    onClick={() => setLanguage(lang)}
                    className={`rounded-lg border px-2 py-1.5 font-medium transition ${
                      language === lang
                        ? "border-amber-600 bg-amber-600 text-white"
                        : "border-stone-200 bg-stone-50 text-stone-700 hover:bg-stone-100"
                    }`}
                  >
                    {lang === "vi" ? "Tiếng Việt" : "English"}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2 border-t border-stone-100 pt-3">
              <label className="flex cursor-pointer items-center justify-between">
                <span className="text-stone-700">Cross-encoder rerank</span>
                <input
                  type="checkbox"
                  checked={rerank}
                  onChange={(e) => setRerank(e.target.checked)}
                  className="h-4 w-4 accent-amber-600"
                />
              </label>
              <label className="flex cursor-pointer items-center justify-between">
                <span className="text-stone-700">LLM rewrite/dịch câu hỏi</span>
                <input
                  type="checkbox"
                  checked={useRewrite}
                  onChange={(e) => setUseRewrite(e.target.checked)}
                  className="h-4 w-4 accent-amber-600"
                />
              </label>
              <div className="space-y-1 pt-1">
                <div className="flex justify-between text-stone-700">
                  <span>Số nguồn top-k</span>
                  <span className="font-semibold">{limit}</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={10}
                  value={limit}
                  onChange={(e) => setLimit(Number(e.target.value))}
                  className="w-full accent-amber-600"
                />
              </div>
            </div>
          </div>

          <div className="border-t border-stone-200 p-3 text-[11px] text-stone-500">
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 rounded-full ${healthColor}`} />
              <span className="truncate font-medium text-stone-700">
                {healthError
                  ? "API offline"
                  : health?.status === "ok"
                    ? "Qdrant & Corpus sẵn sàng"
                    : "API degraded"}
              </span>
            </div>
            {health && (
              <p className="mt-1 truncate text-stone-400">
                {health.llm_loaded ? "LLM đã nạp" : "LLM nạp khi hỏi"} •{" "}
                {health.model_name}
              </p>
            )}
            {health?.error && (
              <p className="mt-1 line-clamp-2 text-amber-700">{health.error}</p>
            )}
          </div>
        </aside>
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-stone-200 bg-white/90 px-4 py-2.5 backdrop-blur">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              className="rounded-lg p-1.5 text-stone-500 transition hover:bg-stone-100 hover:text-stone-800"
              aria-label="Ẩn/hiện bộ lọc"
            >
              <PanelLeft className="h-4 w-4" />
            </button>
            <span className="text-sm font-medium text-stone-700">
              {selectedGame
                ? games.find((g) => g.game_id === selectedGame)?.game_name ||
                  selectedGame
                : "Tất cả game (tự động nhận diện)"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {messages.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setMessages([]);
                  setActiveSource(null);
                  setActiveAllSources([]);
                  setSourcePanelOpen(false);
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-stone-200 px-2.5 py-1 text-xs text-stone-600 transition hover:bg-stone-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Xóa chat
              </button>
            )}
            {activeAllSources.length > 0 && (
              <button
                type="button"
                onClick={() => setSourcePanelOpen((v) => !v)}
                className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 transition hover:bg-amber-100"
              >
                Nguồn ({activeAllSources.length})
              </button>
            )}
          </div>
        </header>

        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.length === 0 ? (
              <div className="py-12 text-center">
                <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-700">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h2 className="text-xl font-semibold text-stone-900">
                  Hỏi luật board game có trích dẫn
                </h2>
                <p className="mx-auto mt-2 max-w-lg text-sm text-stone-500">
                  Đặt câu hỏi bằng tiếng Việt hoặc tiếng Anh. Hệ thống sẽ đối
                  chiếu tài liệu luật, phân biệt rõ luật gốc và suy luận, kèm
                  nguồn để bạn tự kiểm tra.
                </p>
                <div className="mt-7 grid gap-2.5 text-left sm:grid-cols-2">
                  {STARTER_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => handleSend(q)}
                      className="rounded-xl border border-stone-200 bg-white px-3.5 py-3 text-xs leading-relaxed text-stone-700 shadow-sm transition hover:border-amber-300 hover:bg-amber-50/40"
                    >
                      {q}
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
                <div className="inline-flex items-center gap-2 rounded-2xl rounded-bl-sm border border-stone-200 bg-white px-4 py-3 text-xs text-stone-500 shadow-sm">
                  <Loader2 className="h-4 w-4 animate-spin text-amber-600" />
                  Đang truy xuất luật và sinh câu trả lời...
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <footer className="border-t border-stone-200 bg-white px-4 py-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="mx-auto flex max-w-3xl items-end gap-2"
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
              placeholder="Hỏi luật hoặc tình huống tranh cãi... (Enter để gửi, Shift+Enter xuống dòng)"
              className="max-h-36 min-h-[42px] flex-1 resize-none rounded-xl border border-stone-200 bg-stone-50 px-3.5 py-2.5 text-sm text-stone-800 outline-none transition focus:border-amber-500 focus:bg-white"
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-xl bg-amber-600 text-white transition hover:bg-amber-700 disabled:cursor-not-allowed disabled:bg-stone-300"
              aria-label="Gửi câu hỏi"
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
