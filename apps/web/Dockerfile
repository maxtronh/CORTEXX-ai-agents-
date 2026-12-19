FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
ARG VITE_CONTROL_API_URL=http://localhost:3000
ENV VITE_CONTROL_API_URL=${VITE_CONTROL_API_URL}
RUN npm run build
FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
