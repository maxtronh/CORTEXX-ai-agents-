import {
  Body, Controller, Get, Headers, HttpException, HttpStatus, Post,
} from "@nestjs/common";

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
}
