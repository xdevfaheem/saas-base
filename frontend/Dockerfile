FROM node:22-alpine AS build
RUN npm install -g pnpm
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY openapi.json /app/openapi.json
COPY frontend/ .
RUN pnpm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/frontend/build ./build
COPY --from=build /app/frontend/package.json ./
EXPOSE 3000
CMD ["node", "build"]
