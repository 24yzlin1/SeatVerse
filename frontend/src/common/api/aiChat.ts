import { endpoints } from "./endpoints";
import { MALFORMED_RESPONSE_MESSAGE, resolveMessage } from "./messages";
import { requestJsonLines } from "./restClient";
import { ApiError, type AIChatRequest } from "./types";

const STREAM_HANDSHAKE_TIMEOUT_MS = 30_000;

export async function streamAiChat(
  body: AIChatRequest,
  onText: (text: string) => void,
  signal: AbortSignal,
): Promise<string[]> {
  let started = false;
  let suggestions: string[] = [];
  await requestJsonLines(
    endpoints.aiChatStream(),
    (value) => {
      if (typeof value !== "object" || value === null || !("type" in value)) {
        throw new ApiError(-1, MALFORMED_RESPONSE_MESSAGE);
      }
      const record = value as Record<string, unknown>;
      if (!started) {
        if (
          record.type === "start" &&
          typeof record.idleTimeoutMs === "number" &&
          Number.isFinite(record.idleTimeoutMs) &&
          record.idleTimeoutMs > 0
        ) {
          started = true;
          return record.idleTimeoutMs;
        }
        throw new ApiError(-1, MALFORMED_RESPONSE_MESSAGE);
      }
      switch (record.type) {
        case "progress":
          return;
        case "delta":
          if (typeof record.text === "string") {
            onText(record.text);
            return;
          }
          break;
        case "done":
          if (
            Array.isArray(record.suggestions) &&
            record.suggestions.every(
              (suggestion) => typeof suggestion === "string",
            )
          ) {
            suggestions = record.suggestions;
            return "done";
          }
          break;
        case "error":
          if (
            typeof record.code === "number" &&
            typeof record.message === "string"
          ) {
            throw new ApiError(
              record.code,
              resolveMessage(record.code, record.message),
            );
          }
          break;
      }
      throw new ApiError(-1, MALFORMED_RESPONSE_MESSAGE);
    },
    { body, signal, timeoutMs: STREAM_HANDSHAKE_TIMEOUT_MS },
  );
  return suggestions;
}
