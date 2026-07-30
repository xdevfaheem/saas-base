FROM node:22-alpine AS deps
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN npm install -g pnpm && pnpm install --frozen-lockfile

FROM deps AS builder
WORKDIR /app
COPY openapi.json ./openapi.json
WORKDIR /app/frontend
COPY frontend/ .
RUN pnpm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/frontend/build ./build
COPY --from=builder /app/frontend/package.json ./package.json
EXPOSE 3000
CMD ["node", "build"]
