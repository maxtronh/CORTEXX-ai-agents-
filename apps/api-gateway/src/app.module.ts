import { Module } from "@nestjs/common";
import { HealthController } from "./health.controller";
import { RegistryController } from "./registry.controller";
import { JobsController } from "./jobs.controller";
@Module({ controllers: [HealthController, RegistryController, JobsController] })
export class AppModule {}
