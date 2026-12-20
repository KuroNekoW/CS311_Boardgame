import type {
  ChatRequest,
  ChatResponse,
  ChunkSourceDetail,
  GameInfo,
  HealthResponse,
  StreamStepEvent,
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

export async function streamChat(
  payload: ChatRequest,
  handlers: {
    onStep?: (step: StreamStepEvent) => void;
    onResult?: (result: ChatResponse) => void;
  },
): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE_URL}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  if (!res.body) {
    throw new Error("Streaming response body is unavailable.");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalResult: ChatResponse | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";

    for (const block of blocks) {
      const lines = block.split("\n");
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) continue;
      const rawData = dataLines.join("\n");
      const parsed = JSON.parse(rawData) as unknown;

      if (eventName === "step") {
        handlers.onStep?.(parsed as StreamStepEvent);
      } else if (eventName === "result") {
        finalResult = parsed as ChatResponse;
        handlers.onResult?.(finalResult);
      } else if (eventName === "error") {
        const err = parsed as { detail?: string };
        throw new Error(err.detail || "Streaming error");
      }
    }
  }

  if (!finalResult) {
    throw new Error("Stream ended before receiving a final answer.");
  }
  return finalResult;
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
