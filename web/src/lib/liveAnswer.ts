// Runs the student and hands over its answer while it is still being written.
import { API_URL, ApiError, type Extraction, type TryResult } from "./api";

type StreamLine = { text?: string; result?: TryResult; error?: string };

// The API sends one JSON object per line: pieces of text, then the checked result.
export async function runLive(
  body: { sample_id?: string; text?: string },
  onText: (written: string) => void,
  signal: AbortSignal,
): Promise<TryResult> {
  const response = await fetch(`${API_URL}/api/try/stream`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const detail = await response.json().catch(() => null);
    const message = typeof detail?.detail === "string" ? detail.detail : `Request failed (${response.status})`;
    throw new ApiError(message, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let waiting = "";
  let written = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    waiting += decoder.decode(value, { stream: true });
    const lines = waiting.split("\n");
    waiting = lines.pop() ?? "";
    for (const line of lines) {
      const event = JSON.parse(line) as StreamLine;
      if (event.error) throw new ApiError(event.error, 503);
      if (event.result) return event.result;
      written += event.text ?? "";
      onText(written);
    }
  }
  throw new ApiError("The connection closed before the answer was finished. Try again.", 503);
}

/** The finished part of an unfinished JSON object: everything up to the last complete value. */
export function readPartial(text: string): Partial<Extraction> {
  const start = text.indexOf("{");
  if (start < 0) return {};
  const open: string[] = [];
  let inString = false;
  let best = "{}";
  for (let index = start; index < text.length; index++) {
    const character = text[index];
    if (inString) {
      if (character === "\\") index++;
      else if (character === '"') inString = false;
    } else if (character === '"') {
      inString = true;
    } else if (character === "{" || character === "[") {
      open.push(character === "{" ? "}" : "]");
    } else if (character === "}" || character === "]") {
      open.pop();
      best = text.slice(start, index + 1) + [...open].reverse().join("");
    } else if (character === ",") {
      best = text.slice(start, index) + [...open].reverse().join("");
    }
  }
  try {
    return JSON.parse(best) as Partial<Extraction>;
  } catch {
    return {};
  }
}
