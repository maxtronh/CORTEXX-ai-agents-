import { Controller, Get } from "@nestjs/common";
@Controller("health")
export class HealthController {
  @Get()
  health() { return { status: "ok", service: "cortexx-control-plane", version: "0.2.0" }; }
}
