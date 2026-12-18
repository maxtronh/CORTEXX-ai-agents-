import {
  Body, Controller, Get, Headers, HttpException, HttpStatus, Param, Post,
} from "@nestjs/common";

@Controller("api/workbench")
export class WorkbenchController {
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
        signal: AbortSignal.timeout(10000),
      });
      const text = await response.text();
      let payload: unknown = null;
      if (text) {
        try { payload = JSON.parse(text); }
        catch { payload = { detail: "Invalid response from AI engine" }; }
      }
      if (!response.ok) {
        throw new HttpException(payload ?? { detail: "Workbench request failed" }, response.status);
      }
      return payload;
    } catch (error) {
      if (error instanceof HttpException) throw error;
      throw new HttpException(
        { detail: "Workbench service is temporarily unavailable" },
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }

  @Get("sessions")
  listSessions(@Headers("authorization") authorization: string | undefined) {
    return this.forward("/api/workbench/sessions", "GET", authorization);
  }

  @Post("sessions")
  createSession(
    @Headers("authorization") authorization: string | undefined,
    @Body() body: unknown,
  ) {
    return this.forward("/api/workbench/sessions", "POST", authorization, body);
  }

  @Get("sessions/:sessionId")
  getSession(
    @Param("sessionId") sessionId: string,
    @Headers("authorization") authorization: string | undefined,
  ) {
    return this.forward(`/api/workbench/sessions/${encodeURIComponent(sessionId)}`, "GET", authorization);
  }

  @Post("sessions/:sessionId/messages")
  appendMessage(
    @Param("sessionId") sessionId: string,
    @Headers("authorization") authorization: string | undefined,
    @Body() body: unknown,
  ) {
    return this.forward(
      `/api/workbench/sessions/${encodeURIComponent(sessionId)}/messages`,
      "POST", authorization, body,
    );
  }
}
