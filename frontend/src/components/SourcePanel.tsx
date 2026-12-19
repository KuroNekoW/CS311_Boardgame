"use client";

import { useEffect, useState } from "react";
import { BookOpen, ExternalLink, Loader2, X } from "lucide-react";

import { fetchSourceDetail } from "@/lib/api";
import {
  formatHeadingPath,
  getPrimaryChunkId,
  getSourceLabel,
  type ChunkSourceDetail,
  type SourceItem,
} from "@/lib/types";

interface SourcePanelProps {
  source: SourceItem | null;
  sourceLabel?: string;
  allSources: SourceItem[];
  onSelect: (source: SourceItem, label: string) => void;
  onClose: () => void;
}

const TIER_LABEL: Record<string, { text: string; cls: string }> = {
  publisher_official: {
    text: "Official Publisher",
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  official_organized_play: {
    text: "Official Tournament",
    cls: "bg-teal-50 text-teal-700 border-teal-200",
  },
  secondary_reference: {
    text: "Nguồn thứ cấp",
    cls: "bg-amber-50 text-amber-800 border-amber-200",
  },
  community: {
    text: "Cộng đồng",
    cls: "bg-slate-100 text-slate-700 border-slate-200",
  },
  unknown: {
    text: "Chưa rõ nguồn",
    cls: "bg-slate-100 text-slate-600 border-slate-200",
  },
};

export function SourcePanel({
  source,
  sourceLabel,
  allSources,
  onSelect,
  onClose,
}: SourcePanelProps) {
  const [detail, setDetail] = useState<ChunkSourceDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const primaryChunkId = getPrimaryChunkId(source);

  useEffect(() => {
    if (!primaryChunkId) {
      setDetail(null);
      setError(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchSourceDetail(primaryChunkId)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Không tải được chunk");
          setDetail(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [primaryChunkId]);

  const activeTier =
    TIER_LABEL[detail?.source_tier || source?.source_tier || "unknown"] ||
    TIER_LABEL.unknown;
  const heading = formatHeadingPath(detail?.heading_path || source?.heading_path);
  const displayUrl = detail?.source_url || source?.source_url;
  const displayText =
    detail?.markdown_content || detail?.text || source?.text || "";

  return (
    <aside className="flex h-full w-full flex-col border-l border-stone-200 bg-white lg:w-96">
      <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-amber-700" />
          <h2 className="text-sm font-semibold text-stone-800">
            Nguồn trích dẫn {sourceLabel ? `(${sourceLabel})` : ""}
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1 text-stone-400 transition hover:bg-stone-100 hover:text-stone-700"
          aria-label="Đóng bảng nguồn"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {allSources.length > 0 && (
        <div className="flex flex-wrap gap-1.5 border-b border-stone-100 px-4 py-2.5">
          {allSources.map((item, idx) => {
            const label = getSourceLabel(item, idx);
            const itemChunkId = getPrimaryChunkId(item);
            const active =
              Boolean(itemChunkId) && itemChunkId === primaryChunkId;
            return (
              <button
                key={`${label}-${itemChunkId || idx}`}
                type="button"
                onClick={() => onSelect(item, label)}
                className={`rounded-md border px-2 py-0.5 text-xs font-medium transition ${
                  active
                    ? "border-amber-600 bg-amber-600 text-white"
                    : "border-stone-200 bg-stone-50 text-stone-700 hover:border-amber-300 hover:bg-amber-50"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4">
        {!source ? (
          <p className="text-sm text-stone-500">
            Chọn một nhãn nguồn như <span className="font-medium">[S1]</span>{" "}
            trong câu trả lời để xem đoạn luật gốc và thông tin phiên bản.
          </p>
        ) : (
          <div className="space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-stone-900">
                {detail?.title || source.title || source.doc_id || source.chunk_id}
              </h3>
              {heading && (
                <p className="mt-1 text-xs text-stone-500">{heading}</p>
              )}
            </div>

            <div className="flex flex-wrap gap-1.5">
              <span
                className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${activeTier.cls}`}
              >
                {activeTier.text}
              </span>
              {(detail?.game_id || source.game_id) && (
                <span className="rounded-full border border-stone-200 bg-stone-50 px-2 py-0.5 text-[11px] text-stone-600">
                  {detail?.game_id || source.game_id}
                </span>
              )}
              {(detail?.edition || source.edition) && (
                <span className="rounded-full border border-stone-200 bg-stone-50 px-2 py-0.5 text-[11px] text-stone-600">
                  Edition: {detail?.edition || source.edition}
                </span>
              )}
              {(detail?.expansion_id || source.expansion_id) && (
                <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] text-indigo-700">
                  Expansion: {detail?.expansion_id || source.expansion_id}
                </span>
              )}
            </div>

            {(source.rerank_score != null || source.retrieval_score != null) && (
              <div className="flex gap-3 rounded-lg bg-stone-50 px-3 py-2 text-[11px] text-stone-600">
                {source.rerank_score != null && (
                  <span>
                    Rerank:{" "}
                    <strong className="text-stone-800">
                      {source.rerank_score.toFixed(3)}
                    </strong>
                  </span>
                )}
                {source.retrieval_score != null && (
                  <span>
                    Retrieval:{" "}
                    <strong className="text-stone-800">
                      {source.retrieval_score.toFixed(4)}
                    </strong>
                  </span>
                )}
              </div>
            )}

            <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
              {loading ? (
                <div className="flex items-center gap-2 text-xs text-stone-500">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Đang tải nội dung chunk...
                </div>
              ) : displayText ? (
                <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-stone-800">
                  {displayText}
                </pre>
              ) : (
                <p className="text-xs text-stone-500">
                  {error || "Không có nội dung văn bản cho chunk này."}
                </p>
              )}
            </div>

            <div className="space-y-1 border-t border-stone-100 pt-3 text-[11px] text-stone-500">
              <p className="break-all">
                <span className="font-medium text-stone-600">Chunk ID:</span>{" "}
                {primaryChunkId || "N/A"}
              </p>
              {(detail?.rights_status || source.rights_status) && (
                <p>
                  <span className="font-medium text-stone-600">Rights:</span>{" "}
                  {detail?.rights_status || source.rights_status}
                </p>
              )}
              {displayUrl && (
                <a
                  href={displayUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 pt-1 font-medium text-amber-700 hover:text-amber-800 hover:underline"
                >
                  Mở nguồn gốc
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
