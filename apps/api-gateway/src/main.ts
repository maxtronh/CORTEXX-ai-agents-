import "reflect-metadata";
import { NestFactory } from "@nestjs/core";
import { AppModule } from "./app.module";
async function bootstrap() {
  const app = await NestFactory.create(AppModule);
  app.enableCors({ origin: process.env.WEB_ORIGIN?.split(",") ?? ["http://localhost:5173"] });
  const port = Number(process.env.PORT ?? 3000);
  await app.listen(port, "0.0.0.0");
}
void bootstrap();
