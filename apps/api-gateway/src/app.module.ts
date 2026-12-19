import { Module } from "@nestjs/common";
import { HealthController } from "./health.controller";
import { RegistryController } from "./registry.controller";
import { JobsController } from "./jobs.controller";
import { AuthController } from "./auth.controller";
import { ModelsController } from "./models.controller";
import { WorkbenchController } from "./workbench.controller";
import { ArtifactsController } from "./artifacts.controller";

@Module({
  controllers: [HealthController, RegistryController, JobsController, AuthController, ModelsController, WorkbenchController, ArtifactsController],
})
export class AppModule {}
