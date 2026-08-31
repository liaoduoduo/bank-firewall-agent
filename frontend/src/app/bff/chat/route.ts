// Chat SSE 同源 BFF：浏览器 → Next.js /bff/chat → FastAPI /api/chat
// 使用 ReadableStream 逐块透传，避免 Next rewrites 对 SSE 的整包缓冲。
import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export async function POST(request: NextRequest) {
  const body = await request.text();
  const controller = new AbortController();

  request.signal.addEventListener("abort", () => controller.abort(), { once: true });

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body,
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (error) {
    return new Response(
      `event: error\ndata: ${JSON.stringify({ message: `Backend 连接失败：${String(error)}` })}\n\n`,
      {
        status: 502,
        headers: { "Content-Type": "text/event-stream; charset=utf-8" },
      }
    );
  }

  if (!upstream.ok || !upstream.body) {
    const detail = await upstream.text();
    return new Response(
      `event: error\ndata: ${JSON.stringify({ message: detail || `Backend 返回 ${upstream.status}` })}\n\n`,
      {
        status: upstream.status,
        headers: { "Content-Type": "text/event-stream; charset=utf-8" },
      }
    );
  }

  // 显式创建逐块透传流，不等待完整上游响应。
  const reader = upstream.body.getReader();
  const stream = new ReadableStream<Uint8Array>({
    async pull(streamController) {
      try {
        const { done, value } = await reader.read();
        if (done) {
          streamController.close();
          return;
        }
        streamController.enqueue(value);
      } catch (error) {
        if (!controller.signal.aborted) {
          streamController.error(error);
        } else {
          streamController.close();
        }
      }
    },
    cancel() {
      controller.abort();
      reader.cancel().catch(() => undefined);
    },
  });

  return new Response(stream, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-store, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
      "Content-Encoding": "identity",
    },
  });
}
