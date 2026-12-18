import {
  Body, Controller, Get, Headers, HttpCode, HttpException, HttpStatus, Post,
} from "@nestjs/common";

@Controller("api/auth")
export class AuthController {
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
        signal: AbortSignal.timeout(15000),
      });
      const text = await response.text();
      let payload: unknown = null;
      if (text) {
        try { payload = JSON.parse(text); }
        catch { payload = { detail: "Invalid response from AI engine" }; }
      }
      if (!response.ok) {
        throw new HttpException(payload ?? { detail: "Authentication request failed" }, response.status);
      }
      return payload;
    } catch (error) {
      if (error instanceof HttpException) throw error;
      throw new HttpException(
        { detail: "Identity service is temporarily unavailable" },
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }

  @Post("register")
  @HttpCode(HttpStatus.CREATED)
  register(@Body() body: unknown) {
    return this.forward("/api/auth/register", "POST", undefined, body);
  }

  @Post("login")
  @HttpCode(HttpStatus.OK)
  login(@Body() body: unknown) {
    return this.forward("/api/auth/login", "POST", undefined, body);
  }

  @Post("refresh")
  @HttpCode(HttpStatus.OK)
  refresh(@Body() body: unknown) {
    return this.forward("/api/auth/refresh", "POST", undefined, body);
  }

  @Post("logout")
  @HttpCode(HttpStatus.NO_CONTENT)
  logout(@Body() body: unknown) {
    return this.forward("/api/auth/logout", "POST", undefined, body);
  }

  @Post("password")
  @HttpCode(HttpStatus.OK)
  changePassword(
    @Headers("authorization") authorization: string | undefined,
    @Body() body: unknown,
  ) {
    return this.forward("/api/auth/password", "POST", authorization, body);
  }

  @Get("me")
  me(@Headers("authorization") authorization: string | undefined) {
    return this.forward("/api/auth/me", "GET", authorization);
  }

  @Get("admin/users")
  listUsers(@Headers("authorization") authorization: string | undefined) {
    return this.forward("/api/auth/admin/users", "GET", authorization);
  }
}
