import {
  Body, Controller, Get, Headers, HttpException, HttpStatus, Post, Res,
} from "@nestjs/common";
type StreamResponse = {
  status(code: number): StreamResponse;
  json(body: unknown): StreamResponse;
  type(contentType: string): StreamResponse;
  send(body: string): StreamResponse;
  setHeader(name: string, value: string): void;
  flushHeaders(): void;
  write(chunk: Uint8Array): boolean;
  end(): void;
  on(event: "close", listener: () => void): void;
  off(event: "close", listener: () => void): void;
  readonly destroyed: boolean;
};

@Controller("api/models")
export class ModelsController {
  private async forward(
    path: string,
    method: "GET" | "POST",
    authorization?: string,
    body?: unknown,
  ): Promise<unknown> {
    const base = (process.env.AI_ENGINE_URL ?? "http://localhost:8001").replace(/\/$/, "");
    const headers: Record<string, string> = {};
    if (authorization) headers.authorization = authorization;
    if (body !== undefined) headers["content-type"] = "application/json";
    try {
      const response = await fetch(`${base}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(method === "POST" ? 125000 : 10000),
      });
      const text = await response.text();
      let payload: unknown = null;
      if (text) {
        try { payload = JSON.parse(text); }
        catch { payload = { detail: "Invalid response from AI engine" }; }
      }
      if (!response.ok) {
        throw new HttpException(payload ?? { detail: "Model request failed" }, response.status);
      }
      return payload;
    } catch (error) {
      if (error instanceof HttpException) throw error;
      throw new HttpException(
        { detail: "Model provider is temporarily unavailable" },
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }

  @Get()
  listModels(@Headers("authorization") authorization: string | undefined) {
    return this.forward("/api/models", "GET", authorization);
  }

  @Post("chat")
  chat(
    @Headers("authorization") authorization: string | undefined,
    @Body() body: unknown,
  ) {
    return this.forward("/api/models/chat", "POST", authorization, body);
  }

  @Post("chat/stream")
  async streamChat(
    @Headers("authorization") authorization: string | undefined,
    @Body() body: unknown,
    @Res() response: StreamResponse,
  ): Promise<void> {
    const base = (process.env.AI_ENGINE_URL ?? "http://localhost:8001").replace(/\/$/, "");
    let upstream: globalThis.Response;
    try {
      upstream = await fetch(`${base}/api/models/chat/stream`, {
        method: "POST",
        headers: {
          ...(authorization ? { authorization } : {}),
          "content-type": "application/json",
        },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(125000),
      });
    } catch {
      response.status(503).json({ detail: "Model provider is temporarily unavailable" });
      return;
    }
    if (!upstream.ok) {
      const text = await upstream.text();
      response.status(upstream.status).type("application/json").send(
        text || JSON.stringify({ detail: "Model stream request failed" }),
      );
      return;
    }
    response.status(200);
    response.setHeader("Content-Type", "application/x-ndjson; charset=utf-8");
    response.setHeader("Cache-Control", "no-cache, no-transform");
    response.setHeader("X-Accel-Buffering", "no");
    response.flushHeaders();
    const reader = upstream.body?.getReader();
    if (!reader) { response.end(); return; }
    const onClose = () => { void reader.cancel().catch(() => undefined); };
    response.on("close", onClose);
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done || response.destroyed) break;
        response.write(Buffer.from(value));
      }
      if (!response.destroyed) response.end();
    } catch {
      if (!response.destroyed) response.end();
    } finally {
      response.off("close", onClose);
      await reader.cancel().catch(() => undefined);
    }
  }

}
