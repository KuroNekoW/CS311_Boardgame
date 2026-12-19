"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Scale,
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
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  source_interpretation: {
    label: "Diễn giải từ luật",
    cls: "bg-sky-50 text-sky-700 border-sky-200",
  },
  house_rule_suggestion: {
    label: "Đề xuất house rule",
    cls: "bg-purple-50 text-purple-700 border-purple-200",
  },
  insufficient_evidence: {
    label: "Thiếu bằng chứng",
    cls: "bg-amber-50 text-amber-800 border-amber-200",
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
        <div className="max-w-[82%] rounded-2xl rounded-br-sm bg-stone-900 px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  if (message.error) {
    return (
      <div className="flex justify-start">
        <div className="max-w-[88%] rounded-2xl rounded-bl-sm border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          <div className="flex items-center gap-2 font-medium">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Không thể xử lý câu hỏi
          </div>
          <p className="mt-1 text-xs text-red-700">{message.error}</p>
        </div>
      </div>
    );
  }

  const res = message.response;
  const answer = res?.answer;
  const sources = res?.sources || [];
  const warnings = res?.warnings || [];
  const basisInfo = answer
    ? BASIS_BADGE[answer.answer_basis] || BASIS_BADGE.insufficient_evidence
    : null;

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[90%] space-y-3 rounded-2xl rounded-bl-sm border border-stone-200 bg-white px-4 py-3.5 shadow-sm">
        {answer && basisInfo && (
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${basisInfo.cls}`}
            >
              <Scale className="h-3 w-3" />
              {basisInfo.label}
            </span>
            {answer.status === "needs_clarification" && (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
                <HelpCircle className="h-3 w-3" />
                Cần làm rõ thêm
              </span>
            )}
            {res?.latency_ms != null && (
              <span className="ml-auto text-[11px] text-stone-400">
                {(res.latency_ms / 1000).toFixed(1)}s
              </span>
            )}
          </div>
        )}

        <div className="whitespace-pre-wrap text-sm leading-relaxed text-stone-800">
          {answer?.answer || message.content}
        </div>

        {answer?.clarification_question && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            <strong>Cần xác nhận:</strong> {answer.clarification_question}
          </div>
        )}

        {answer?.claims && answer.claims.length > 0 && (
          <div className="space-y-1 border-t border-stone-100 pt-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-stone-400">
              Điểm chính
            </p>
            <ul className="list-disc space-y-1 pl-4 text-xs text-stone-700">
              {answer.claims.map((claim, idx) => (
                <li key={idx}>{claim}</li>
              ))}
            </ul>
          </div>
        )}

        {sources.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 border-t border-stone-100 pt-2.5">
            <span className="mr-1 text-[11px] font-medium text-stone-500">
              Nguồn:
            </span>
            {sources.map((src, idx) => {
              const label = getSourceLabel(src, idx);
              const isCited = answer?.citations?.includes(label);
              return (
                <button
                  key={`${label}-${getPrimaryChunkId(src) || idx}`}
                  type="button"
                  onClick={() => onSelectSource(src, label, sources)}
                  className={`rounded-md border px-2 py-0.5 text-xs font-medium transition ${
                    isCited
                      ? "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100"
                      : "border-stone-200 bg-stone-50 text-stone-600 hover:border-stone-300 hover:bg-stone-100"
                  }`}
                  title={src.title || getPrimaryChunkId(src)}
                >
                  [{label}]{" "}
                  <span className="hidden max-w-[140px] truncate align-bottom sm:inline-block">
                    {src.title || src.game_id || src.doc_id}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {((answer?.caveats && answer.caveats.length > 0) ||
          warnings.length > 0) && (
          <div className="space-y-1 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-[11px] text-stone-600">
            <div className="flex items-center gap-1 font-medium text-stone-700">
              <AlertTriangle className="h-3 w-3 text-amber-600" />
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

        <div className="flex items-center justify-between border-t border-stone-100 pt-2">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => onFeedback?.(message.id, "up")}
              className={`rounded-md p-1.5 transition ${
                message.feedback === "up"
                  ? "bg-emerald-50 text-emerald-700"
                  : "text-stone-400 hover:bg-stone-100 hover:text-stone-700"
              }`}
              title="Câu trả lời hữu ích"
            >
              <ThumbsUp className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => onFeedback?.(message.id, "down")}
              className={`rounded-md p-1.5 transition ${
                message.feedback === "down"
                  ? "bg-red-50 text-red-600"
                  : "text-stone-400 hover:bg-stone-100 hover:text-stone-700"
              }`}
              title="Báo câu trả lời chưa đúng"
            >
              <ThumbsDown className="h-3.5 w-3.5" />
            </button>
          </div>

          {(res?.query_rewrite || res?.timings_ms) && (
            <button
              type="button"
              onClick={() => setShowDebug((v) => !v)}
              className="inline-flex items-center gap-1 text-[11px] text-stone-400 hover:text-stone-700"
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

        {showDebug && (res?.query_rewrite || res?.timings_ms) && (
          <div className="space-y-1 rounded-lg bg-stone-50 px-3 py-2 text-[11px] text-stone-600">
            {res?.timings_ms && Object.keys(res.timings_ms).length > 0 && (
              <p>
                <strong>Thời gian:</strong>{" "}
                {Object.entries(res.timings_ms)
                  .map(([k, v]) => `${k.replace("_ms", "")}: ${(v / 1000).toFixed(2)}s`)
                  .join(" • ")}
              </p>
            )}
            {res?.query_rewrite && (
              <p>
                <strong>Câu dịch tìm kiếm:</strong>{" "}
                {res.query_rewrite.translated_query}
              </p>
            )}
            {res?.classification?.effective_game_id != null && (
              <p>
                <strong>Game lọc:</strong>{" "}
                {String(res.classification.effective_game_id)}
              </p>
            )}
            {res?.query_rewrite?.preserved_terms &&
              res.query_rewrite.preserved_terms.length > 0 && (
                <p>
                  <strong>Thuật ngữ giữ lại:</strong>{" "}
                  {res.query_rewrite.preserved_terms.join(", ")}
                </p>
              )}
          </div>
        )}
      </div>
    </div>
  );
}
