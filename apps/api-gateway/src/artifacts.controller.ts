import {
  BadRequestException, Body, Controller, Delete, Get, Headers, HttpException,
  HttpStatus, Param, Post, Query, Res, UploadedFile, UseInterceptors,
} from "@nestjs/common";
import { FileInterceptor } from "@nestjs/platform-express";

@Controller("api/artifacts")
export class ArtifactsController {
  private readonly base = (process.env.AI_ENGINE_URL ?? "http://localhost:8001").replace(/\/$/, "");

  private async forward(path: string, init: RequestInit): Promise<Response> {
    try {
      const response = await fetch(`${this.base}${path}`, {
        ...init,
        signal: AbortSignal.timeout(60000),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: "Artifact request failed" }));
        throw new HttpException(payload, response.status);
      }
      return response;
    } catch (error) {
      if (error instanceof HttpException) throw error;
      throw new HttpException(
        { detail: "Artifact service is temporarily unavailable" },
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }

  @Post()
  @UseInterceptors(FileInterceptor("file", { limits: { fileSize: 25 * 1024 * 1024 } }))
  async upload(
    @Headers("authorization") authorization: string | undefined,
    @Body("project_id") projectId: string,
    @UploadedFile() file: { originalname: string; mimetype: string; buffer: Buffer } | undefined,
  ) {
    if (!authorization) throw new HttpException("Unauthorized", HttpStatus.UNAUTHORIZED);
    if (!projectId || !file) throw new BadRequestException("project_id and file are required");
    const form = new FormData();
    form.append("project_id", projectId);
    form.append("file", new Blob([new Uint8Array(file.buffer)], { type: file.mimetype }), file.originalname);
    const response = await this.forward("/api/artifacts", {
      method: "POST", headers: { authorization }, body: form,
    });
    return response.json();
  }

  @Get()
  async list(
    @Headers("authorization") authorization: string | undefined,
    @Query("project_id") projectId?: string,
    @Query("limit") limit?: string,
  ) {
    const query = new URLSearchParams();
    if (projectId) query.set("project_id", projectId);
    if (limit) query.set("limit", limit);
    const suffix = query.size ? `?${query.toString()}` : "";
    const response = await this.forward("/api/artifacts" + suffix, {
      method: "GET", headers: authorization ? { authorization } : {},
    });
    return response.json();
  }

  @Get(":artifactId")
  async get(
    @Param("artifactId") id: string,
    @Headers("authorization") authorization?: string,
  ) {
    const response = await this.forward(`/api/artifacts/${encodeURIComponent(id)}`, {
      method: "GET", headers: authorization ? { authorization } : {},
    });
    return response.json();
  }

  @Get(":artifactId/extract")
  async extract(
    @Param("artifactId") id: string,
    @Headers("authorization") authorization?: string,
  ) {
    const response = await this.forward(`/api/artifacts/${encodeURIComponent(id)}/extract`, {
      method: "GET", headers: authorization ? { authorization } : {},
    });
    return response.json();
  }

  @Get(":artifactId/download")
  async download(
    @Param("artifactId") id: string,
    @Headers("authorization") authorization: string | undefined,
    @Res() response: any,
  ) {
    const upstream = await this.forward(`/api/artifacts/${encodeURIComponent(id)}/download`, {
      method: "GET", headers: authorization ? { authorization } : {},
    });
    response.status(upstream.status);
    response.setHeader("content-type", upstream.headers.get("content-type") ?? "application/octet-stream");
    const disposition = upstream.headers.get("content-disposition");
    if (disposition) response.setHeader("content-disposition", disposition);
    response.send(Buffer.from(await upstream.arrayBuffer()));
  }

  @Delete(":artifactId")
  async delete(
    @Param("artifactId") id: string,
    @Headers("authorization") authorization?: string,
  ) {
    await this.forward(`/api/artifacts/${encodeURIComponent(id)}`, {
      method: "DELETE", headers: authorization ? { authorization } : {},
    });
    return { deleted: true };
  }
}
