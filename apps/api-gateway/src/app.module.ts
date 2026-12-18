import { Module } from "@nestjs/common";
import { HealthController } from "./health.controller";
import { RegistryController } from "./registry.controller";
import { JobsController } from "./jobs.controller";
import { AuthController } from "./auth.controller";
@Module({ controllers: [HealthController, RegistryController, JobsController, AuthController] })
export class AppModule {}
