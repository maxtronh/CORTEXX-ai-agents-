import { Controller, Get, ServiceUnavailableException } from "@nestjs/common";
@Controller("api/agents")
export class RegistryController {
  @Get()
  async listAgents() {
    const base = process.env.AI_ENGINE_URL ?? "http://localhost:8001";
    try {
      const response = await fetch(`${base}/api/agents`, { signal: AbortSignal.timeout(4000) });
      if (!response.ok) throw new Error(`AI engine returned ${response.status}`);
      return await response.json();
    } catch (error) {
      throw new ServiceUnavailableException({
        message: "Agent registry is temporarily unavailable",
        detail: error instanceof Error ? error.message : "Upstream error",
      });
    }
  }
}
