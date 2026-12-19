import type {
  ChatRequest,
  ChatResponse,
  ChunkSourceDetail,
  GameInfo,
  HealthResponse,
} from "./types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function parseError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: string };
    if (body.detail) return body.detail;
  } catch {
    // Fallback to status text below.
  }
  return `${res.status} ${res.statusText}`;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as HealthResponse;
}

export async function fetchGames(): Promise<GameInfo[]> {
  const res = await fetch(`${API_BASE_URL}/games`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as GameInfo[];
}

export async function sendChat(payload: ChatRequest): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ChatResponse;
}

export async function fetchSourceDetail(
  chunkId: string,
): Promise<ChunkSourceDetail> {
  const encoded = encodeURIComponent(chunkId);
  const res = await fetch(`${API_BASE_URL}/sources/${encoded}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ChunkSourceDetail;
}

export async function submitFeedback(payload: {
  request_id?: string;
  question: string;
  answer: string;
  rating: "up" | "down";
  comment?: string;
  game_id?: string | null;
}): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
}
