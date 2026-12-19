import {
  Body, Controller, Delete, Get, Headers, HttpCode, HttpException, HttpStatus,
  Param, Post, Res,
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

@Controller("api")
export class JobsController {
  private async forward(
    path: string,
    method: "GET" | "POST" | "DELETE",
    authorization?: string,
    body?: unknown,
    idempotencyKey?: string,
  ): Promise<unknown> {
    const base = (process.env.AI_ENGINE_URL ?? "http://localhost:8001").replace(/\/$/, "");
    const headers: Record<string, string> = {};
    if (authorization) headers.authorization = authorization;
    if (body !== undefined) headers["content-type"] = "application/json";
    if (idempotencyKey) headers["idempotency-key"] = idempotencyKey;
    try {
      const response = await fetch(`${base}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(10000),
      });
      const text = await response.text();
      let payload: unknown = null;
      if (text) {
        try { payload = JSON.parse(text); }
        catch { payload = { detail: "Invalid response from AI engine" }; }
      }
      if (!response.ok) {
        throw new HttpException(payload ?? { detail: "AI engine request failed" }, response.status);
      }
      return payload;
    } catch (error) {
      if (error instanceof HttpException) throw error;
      throw new HttpException(
        { detail: "Durable job service is temporarily unavailable" },
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }

  @Get("projects")
  listProjects(
    @Headers("authorization") authorization: string | undefined,
  ) {
    return this.forward("/api/projects", "GET", authorization);
  }

  @Post("projects")
  createProject(
    @Headers("authorization") authorization: string | undefined,
    @Body() body: unknown,
  ) {
    return this.forward("/api/projects", "POST", authorization, body);
  }

  @Post("projects/:projectId/jobs")
  @HttpCode(HttpStatus.ACCEPTED)
  submitJob(
    @Param("projectId") projectId: string,
    @Headers("authorization") authorization: string | undefined,
    @Headers("idempotency-key") idempotencyKey: string | undefined,
    @Body() body: unknown,
  ) {
    return this.forward(
      `/api/projects/${encodeURIComponent(projectId)}/jobs`,
      "POST", authorization, body, idempotencyKey,
    );
  }

  @Get("jobs")
  listJobs(
    @Headers("authorization") authorization: string | undefined,
  ) {
    return this.forward("/api/jobs", "GET", authorization);
  }

  @Get("jobs/:jobId")
  getJob(
    @Param("jobId") jobId: string,
    @Headers("authorization") authorization: string | undefined,
  ) {
    return this.forward(`/api/jobs/${encodeURIComponent(jobId)}`, "GET", authorization);
  }

  @Delete("jobs/:jobId")
  cancelJob(
    @Param("jobId") jobId: string,
    @Headers("authorization") authorization: string | undefined,
  ) {
    return this.forward(`/api/jobs/${encodeURIComponent(jobId)}`, "DELETE", authorization);
  }
  @Get("jobs/:jobId/events")
  async streamJobEvents(
    @Param("jobId") jobId: string,
    @Headers("authorization") authorization: string | undefined,
    @Headers("last-event-id") lastEventId: string | undefined,
    @Res() response: StreamResponse,
  ): Promise<void> {
    const base = (process.env.AI_ENGINE_URL ?? "http://localhost:8001").replace(/\\/$/, "");
    const controller = new AbortController();
    const headers: Record<string, string> = {};
    if (authorization) headers.authorization = authorization;
    if (lastEventId && /^\\d+$/.test(lastEventId)) headers["last-event-id"] = lastEventId;
    let upstream: globalThis.Response;
    try {
      upstream = await fetch(`${base}/api/jobs/${encodeURIComponent(jobId)}/events`, {
        method: "GET",
        headers,
        signal: controller.signal,
      });
    } catch {
      response.status(503).json({ detail: "Durable job event stream is temporarily unavailable" });
      return;
    }
    if (!upstream.ok) {
      const text = await upstream.text();
      response.status(upstream.status).type("application/json").send(
        text || JSON.stringify({ detail: "Job event stream request failed" }),
      );
      return;
    }
    response.status(200);
    response.setHeader("Content-Type", "text/event-stream; charset=utf-8");
    response.setHeader("Cache-Control", "no-cache, no-transform");
    response.setHeader("Connection", "keep-alive");
    response.setHeader("X-Accel-Buffering", "no");
    response.flushHeaders();
    const reader = upstream.body?.getReader();
    if (!reader) { response.end(); return; }
    const onClose = () => {
      controller.abort();
      void reader.cancel().catch(() => undefined);
    };
    response.on("close", onClose);
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done || response.destroyed) break;
        response.write(value);
      }
      if (!response.destroyed) response.end();
    } catch {
      if (!response.destroyed) response.end();
    } finally {
      response.off("close", onClose);
      controller.abort();
      await reader.cancel().catch(() => undefined);
    }
  }
}
