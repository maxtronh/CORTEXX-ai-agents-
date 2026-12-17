import { Module } from "@nestjs/common";
import { HealthController } from "./health.controller";
import { RegistryController } from "./registry.controller";
@Module({ controllers: [HealthController, RegistryController] })
export class AppModule {}
