"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Scale,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";

import {
  getPrimaryChunkId,
  getSourceLabel,
  type AnswerBasis,
  type ChatMessage,
  type SourceItem,
} from "@/lib/types";

interface MessageBubbleProps {
  message: ChatMessage;
  onSelectSource: (
    source: SourceItem,
    label: string,
    allSources: SourceItem[],
  ) => void;
  onFeedback?: (messageId: string, rating: "up" | "down") => void;
}

const BASIS_BADGE: Record<AnswerBasis, { label: string; cls: string }> = {
  direct_rule: {
    label: "Luật trực tiếp",
    cls: "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-700/60 dark:bg-emerald-950/60 dark:text-emerald-300",
  },
  source_interpretation: {
    label: "Diễn giải từ luật",
    cls: "border-sky-300 bg-sky-50 text-sky-800 dark:border-sky-700/60 dark:bg-sky-950/60 dark:text-sky-300",
  },
  house_rule_suggestion: {
    label: "Đề xuất house rule",
    cls: "border-violet-300 bg-violet-50 text-violet-800 dark:border-violet-700/60 dark:bg-violet-950/60 dark:text-violet-300",
  },
  insufficient_evidence: {
    label: "Thiếu bằng chứng",
    cls: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700/60 dark:bg-amber-950/50 dark:text-amber-300",
  },
};

export function MessageBubble({
  message,
  onSelectSource,
  onFeedback,
}: MessageBubbleProps) {
  const [showDebug, setShowDebug] = useState(false);

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-2xl rounded-br-sm border border-[#1a5c46]/30 bg-[#1f6f54] px-4 py-2.5 text-sm leading-relaxed text-[#fdfaf3] shadow-sm dark:border-emerald-700/50 dark:bg-emerald-900/80 dark:text-[#f2ecdd]">
          {message.content}
        </div>
      </div>
    );
  }

  if (message.error) {
    return (
      <div className="flex justify-start">
        <div className="max-w-[88%] rounded-2xl rounded-bl-sm border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900 shadow-sm dark:border-red-800/70 dark:bg-red-950/60 dark:text-red-200">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Không thể xử lý câu hỏi
          </div>
          <p className="mt-1 text-xs text-red-700 dark:text-red-300">
            {message.error}
          </p>
        </div>
      </div>
    );
  }

  const res = message.response;
  const answer = res?.answer;
  const sources = res?.sources || [];
  const warnings = res?.warnings || [];
  const adaptive = res?.adaptive_rag;
  const basisInfo = answer
    ? BASIS_BADGE[answer.answer_basis] || BASIS_BADGE.insufficient_evidence
    : null;

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[92%] space-y-3 rounded-2xl rounded-bl-sm border border-[#dcd0b8] bg-[#fdfaf3] px-5 py-4 shadow-[0_2px_10px_rgba(35,31,26,0.06)] dark:border-[#293c34] dark:bg-[#141f1b] dark:shadow-[0_4px_16px_rgba(0,0,0,0.3)]">
        {answer && basisInfo && (
          <div className="flex flex-wrap items-center gap-2 border-b border-[#ebe3d0] pb-2.5 dark:border-[#22332c]">
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${basisInfo.cls}`}
            >
              <Scale className="h-3 w-3" />
              {basisInfo.label}
            </span>
            {answer.status === "needs_clarification" && (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-900 dark:border-amber-700/60 dark:bg-amber-950/50 dark:text-amber-300">
                <HelpCircle className="h-3 w-3" />
                Cần làm rõ thêm
              </span>
            )}
            {adaptive?.triggered && (
              <span
                className="inline-flex items-center gap-1 rounded-full border border-[#d49a3a]/50 bg-[#f6ebd4] px-2.5 py-0.5 text-[11px] font-medium text-[#7c5012] dark:border-amber-600/40 dark:bg-amber-950/40 dark:text-amber-300"
                title={`Adaptive RAG: ${adaptive.reason || "fallback"} (${adaptive.rounds || 2} vòng)`}
              >
                <Sparkles className="h-3 w-3" />
                Adaptive ({adaptive.rounds || 2} vòng)
              </span>
            )}
            {res?.latency_ms != null && (
              <span className="ml-auto rounded-md bg-[#ebe3d0]/70 px-2 py-0.5 text-[11px] font-medium text-[#665c4c] dark:bg-[#1e2d27] dark:text-[#98a9a0]">
                {(res.latency_ms / 1000).toFixed(1)}s
              </span>
            )}
          </div>
        )}

        <div className="whitespace-pre-wrap text-[14.5px] leading-relaxed text-[#231f1a] dark:text-[#ede6d6]">
          {answer?.answer || message.content}
        </div>

        {answer?.clarification_question && (
          <div className="rounded-xl border border-amber-300 bg-amber-50/90 px-3.5 py-2.5 text-xs text-amber-950 dark:border-amber-700/50 dark:bg-amber-950/40 dark:text-amber-200">
            <strong>Cần xác nhận:</strong> {answer.clarification_question}
          </div>
        )}

        {answer?.claims && answer.claims.length > 0 && (
          <div className="space-y-1.5 rounded-xl border border-[#ebe3d0] bg-[#f7f2e6] px-3.5 py-2.5 dark:border-[#22332c] dark:bg-[#1a2822]">
            <p className="text-[10.5px] font-semibold uppercase tracking-widest text-[#7c6e56] dark:text-[#8ea197]">
              Điểm luật chính
            </p>
            <ul className="list-disc space-y-1 pl-4 text-xs leading-relaxed text-[#3a3328] dark:text-[#d7d0bf]">
              {answer.claims.map((claim, idx) => (
                <li key={idx}>{claim}</li>
              ))}
            </ul>
          </div>
        )}

        {sources.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-[#7c6e56] dark:text-[#8ea197]">
              Tham chiếu:
            </span>
            {sources.map((src, idx) => {
              const label = getSourceLabel(src, idx);
              const isCited = answer?.citations?.includes(label);
              return (
                <button
                  key={`${label}-${getPrimaryChunkId(src) || idx}`}
                  type="button"
                  onClick={() => onSelectSource(src, label, sources)}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                    isCited
                      ? "border-[#c89232] bg-[#f6ebd4] text-[#6d4510] shadow-xs hover:bg-[#eddab2] dark:border-amber-600/60 dark:bg-amber-950/50 dark:text-amber-200 dark:hover:bg-amber-900/60"
                      : "border-[#dcd0b8] bg-[#f3ede0] text-[#5c5243] hover:border-[#c89232]/60 hover:bg-[#ebe3d0] dark:border-[#2b3f36] dark:bg-[#1b2a24] dark:text-[#a8b8b0] dark:hover:border-amber-600/40"
                  }`}
                  title={src.title || getPrimaryChunkId(src)}
                >
                  <span className="font-semibold">[{label}]</span>{" "}
                  <span className="hidden max-w-[150px] truncate align-bottom sm:inline-block">
                    {src.title || src.game_id || src.doc_id}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {((answer?.caveats && answer.caveats.length > 0) ||
          warnings.length > 0) && (
          <div className="space-y-1 rounded-xl border border-[#dfd3bc] bg-[#f5efe2]/80 px-3.5 py-2.5 text-[11px] text-[#5e5445] dark:border-[#2c3f37] dark:bg-[#182520] dark:text-[#9eb0a6]">
            <div className="flex items-center gap-1.5 font-semibold text-[#6b4f1d] dark:text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              Lưu ý & giới hạn nguồn
            </div>
            <ul className="list-disc space-y-0.5 pl-4">
              {(answer?.caveats || []).map((c, i) => (
                <li key={`cav-${i}`}>{c}</li>
              ))}
              {warnings.map((w, i) => (
                <li key={`warn-${i}`}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-[#ebe3d0] pt-2.5 dark:border-[#22332c]">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => onFeedback?.(message.id, "up")}
              className={`rounded-lg p-1.5 transition ${
                message.feedback === "up"
                  ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300"
                  : "text-[#8b7e68] hover:bg-[#ebe3d0] hover:text-[#231f1a] dark:text-[#7f9288] dark:hover:bg-[#1e2e28] dark:hover:text-[#eee7d7]"
              }`}
              title="Câu trả lời hữu ích"
            >
              <ThumbsUp className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => onFeedback?.(message.id, "down")}
              className={`rounded-lg p-1.5 transition ${
                message.feedback === "down"
                  ? "bg-red-100 text-red-700 dark:bg-red-950/70 dark:text-red-300"
                  : "text-[#8b7e68] hover:bg-[#ebe3d0] hover:text-[#231f1a] dark:text-[#7f9288] dark:hover:bg-[#1e2e28] dark:hover:text-[#eee7d7]"
              }`}
              title="Báo câu trả lời chưa đúng"
            >
              <ThumbsDown className="h-3.5 w-3.5" />
            </button>
          </div>

          {(res?.query_rewrite || res?.timings_ms || adaptive?.triggered) && (
            <button
              type="button"
              onClick={() => setShowDebug((v) => !v)}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-[#7c6e56] transition hover:bg-[#ebe3d0] hover:text-[#231f1a] dark:text-[#8ea197] dark:hover:bg-[#1e2e28] dark:hover:text-[#eee7d7]"
            >
              Chi tiết truy vấn
              {showDebug ? (
                <ChevronUp className="h-3 w-3" />
              ) : (
                <ChevronDown className="h-3 w-3" />
              )}
            </button>
          )}
        </div>

        {showDebug && (res?.query_rewrite || res?.timings_ms || adaptive) && (
          <div className="space-y-1.5 rounded-xl border border-[#e3d8c3] bg-[#f3ede0] px-3.5 py-2.5 text-[11px] text-[#4f4638] dark:border-[#24372f] dark:bg-[#111a16] dark:text-[#a8b8b0]">
            {res?.timings_ms && Object.keys(res.timings_ms).length > 0 && (
              <p>
                <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                  Thời gian:
                </strong>{" "}
                {Object.entries(res.timings_ms)
                  .map(([k, v]) => `${k.replace("_ms", "")}: ${(v / 1000).toFixed(2)}s`)
                  .join(" • ")}
              </p>
            )}
            {res?.query_rewrite && (
              <p>
                <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                  Câu dịch tìm kiếm:
                </strong>{" "}
                {res.query_rewrite.translated_query}
              </p>
            )}
            {res?.classification?.effective_game_id != null && (
              <p>
                <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                  Game lọc:
                </strong>{" "}
                {String(res.classification.effective_game_id)}
              </p>
            )}
            {adaptive?.triggered && (
              <p>
                <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                  Adaptive RAG:
                </strong>{" "}
                {adaptive.reason} ({adaptive.rounds} vòng)
                {adaptive.subqueries && adaptive.subqueries.length > 0
                  ? ` — ${adaptive.subqueries.join(" | ")}`
                  : ""}
              </p>
            )}
            {res?.query_rewrite?.preserved_terms &&
              res.query_rewrite.preserved_terms.length > 0 && (
                <p>
                  <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                    Thuật ngữ giữ lại:
                  </strong>{" "}
                  {res.query_rewrite.preserved_terms.join(", ")}
                </p>
              )}
          </div>
        )}
      </div>
    </div>
  );
}
