import {
  Body, Controller, Delete, Get, Headers, HttpCode, HttpException, HttpStatus,
  Param, Post,
} from "@nestjs/common";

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
}
