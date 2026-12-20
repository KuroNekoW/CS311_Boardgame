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
    cls: "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-700/60 dark:bg-emerald-950/60 dark:text-emerald-300",
  },
  official_organized_play: {
    text: "Official Tournament",
    cls: "border-teal-300 bg-teal-50 text-teal-800 dark:border-teal-700/60 dark:bg-teal-950/60 dark:text-teal-300",
  },
  secondary_reference: {
    text: "Nguồn thứ cấp",
    cls: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-700/60 dark:bg-amber-950/50 dark:text-amber-300",
  },
  community: {
    text: "Cộng đồng",
    cls: "border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300",
  },
  unknown: {
    text: "Chưa rõ nguồn",
    cls: "border-stone-300 bg-stone-100 text-stone-600 dark:border-[#344940] dark:bg-[#1e2e28] dark:text-[#9eb0a6]",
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
    <aside className="flex h-full w-full flex-col border-l border-[#dcd0b8] bg-[#fdfaf3] shadow-lg dark:border-[#293c34] dark:bg-[#141f1b] lg:w-96">
      <div className="flex items-center justify-between border-b border-[#dcd0b8] px-4 py-3.5 dark:border-[#293c34]">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#f6ebd4] text-[#9a6719] dark:bg-amber-950/60 dark:text-amber-300">
            <BookOpen className="h-4 w-4" />
          </div>
          <h2 className="font-display text-sm font-semibold text-[#231f1a] dark:text-[#eee7d7]">
            Sổ luật trích dẫn {sourceLabel ? `(${sourceLabel})` : ""}
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg p-1.5 text-[#7c6e56] transition hover:bg-[#ebe3d0] hover:text-[#231f1a] dark:text-[#8ea197] dark:hover:bg-[#1e2e28] dark:hover:text-[#eee7d7]"
          aria-label="Đóng bảng nguồn"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {allSources.length > 0 && (
        <div className="flex flex-wrap gap-1.5 border-b border-[#ebe3d0] px-4 py-2.5 dark:border-[#22332c]">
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
                className={`rounded-lg border px-2.5 py-0.5 text-xs font-semibold transition ${
                  active
                    ? "border-[#1f6f54] bg-[#1f6f54] text-[#fdfaf3] dark:border-emerald-600 dark:bg-emerald-700"
                    : "border-[#dcd0b8] bg-[#f3ede0] text-[#5c5243] hover:border-[#c89232] hover:bg-[#f6ebd4] dark:border-[#2b3f36] dark:bg-[#1b2a24] dark:text-[#a8b8b0] dark:hover:border-amber-600/50"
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
          <p className="text-sm leading-relaxed text-[#665c4c] dark:text-[#98a9a0]">
            Chọn một nhãn nguồn như <span className="font-semibold">[S1]</span>{" "}
            trong câu trả lời để mở đoạn luật gốc và thông tin phiên bản.
          </p>
        ) : (
          <div className="space-y-4">
            <div>
              <h3 className="font-display text-base font-semibold leading-snug text-[#231f1a] dark:text-[#eee7d7]">
                {detail?.title || source.title || source.doc_id || source.chunk_id}
              </h3>
              {heading && (
                <p className="mt-1 text-xs text-[#665c4c] dark:text-[#98a9a0]">
                  {heading}
                </p>
              )}
            </div>

            <div className="flex flex-wrap gap-1.5">
              <span
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${activeTier.cls}`}
              >
                {activeTier.text}
              </span>
              {(detail?.game_id || source.game_id) && (
                <span className="rounded-full border border-[#dcd0b8] bg-[#f3ede0] px-2.5 py-0.5 text-[11px] font-medium text-[#5c5243] dark:border-[#2b3f36] dark:bg-[#1b2a24] dark:text-[#c7d3cc]">
                  {detail?.game_id || source.game_id}
                </span>
              )}
              {(detail?.edition || source.edition) && (
                <span className="rounded-full border border-[#dcd0b8] bg-[#f3ede0] px-2.5 py-0.5 text-[11px] text-[#5c5243] dark:border-[#2b3f36] dark:bg-[#1b2a24] dark:text-[#c7d3cc]">
                  Edition: {detail?.edition || source.edition}
                </span>
              )}
              {(detail?.expansion_id || source.expansion_id) && (
                <span className="rounded-full border border-indigo-300 bg-indigo-50 px-2.5 py-0.5 text-[11px] text-indigo-800 dark:border-indigo-700/60 dark:bg-indigo-950/50 dark:text-indigo-300">
                  Expansion: {detail?.expansion_id || source.expansion_id}
                </span>
              )}
            </div>

            {(source.rerank_score != null || source.retrieval_score != null) && (
              <div className="flex gap-4 rounded-xl border border-[#ebe3d0] bg-[#f3ede0] px-3.5 py-2 text-[11px] text-[#5c5243] dark:border-[#24372f] dark:bg-[#1b2a24] dark:text-[#a8b8b0]">
                {source.rerank_score != null && (
                  <span>
                    Rerank:{" "}
                    <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                      {source.rerank_score.toFixed(3)}
                    </strong>
                  </span>
                )}
                {source.retrieval_score != null && (
                  <span>
                    Retrieval:{" "}
                    <strong className="text-[#231f1a] dark:text-[#eee7d7]">
                      {source.retrieval_score.toFixed(4)}
                    </strong>
                  </span>
                )}
              </div>
            )}

            <div className="rounded-xl border border-[#dcd0b8] bg-[#f7f2e6] p-3.5 dark:border-[#293c34] dark:bg-[#101916]">
              {loading ? (
                <div className="flex items-center gap-2 text-xs text-[#665c4c] dark:text-[#98a9a0]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-[#b4781f] dark:text-amber-400" />
                  Đang tải nội dung chunk...
                </div>
              ) : displayText ? (
                <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#2c261d] dark:text-[#e3dccb]">
                  {displayText}
                </pre>
              ) : (
                <p className="text-xs text-[#665c4c] dark:text-[#98a9a0]">
                  {error || "Không có nội dung văn bản cho chunk này."}
                </p>
              )}
            </div>

            <div className="space-y-1.5 border-t border-[#ebe3d0] pt-3 text-[11px] text-[#665c4c] dark:border-[#22332c] dark:text-[#8ea197]">
              <p className="break-all">
                <span className="font-semibold text-[#473e31] dark:text-[#c7d3cc]">
                  Chunk ID:
                </span>{" "}
                {primaryChunkId || "N/A"}
              </p>
              {(detail?.rights_status || source.rights_status) && (
                <p>
                  <span className="font-semibold text-[#473e31] dark:text-[#c7d3cc]">
                    Rights:
                  </span>{" "}
                  {detail?.rights_status || source.rights_status}
                </p>
              )}
              {displayUrl && (
                <a
                  href={displayUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 pt-1 font-semibold text-[#1f6f54] hover:underline dark:text-emerald-400"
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
