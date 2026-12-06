# Image du tableau de bord Next.js, voir docs/ARCHITECTURE.md §7.
# Construite depuis la racine du dépôt (context: ..) pour accéder à frontend/.
FROM node:22-slim AS deps
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

FROM node:22-slim AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY frontend/ .
# Next.js intègre NEXT_PUBLIC_* au build : l'URL de l'API vue du navigateur se fixe ici
# (build.args de Compose ; renseigner l'URL publique derrière le reverse proxy Caddy).
ARG NEXT_PUBLIC_GROUNDTRUTH_API=http://127.0.0.1:8100
ARG NEXT_PUBLIC_GROUNDTRUTH_JURY=false
ENV NEXT_PUBLIC_GROUNDTRUTH_API=$NEXT_PUBLIC_GROUNDTRUTH_API
ENV NEXT_PUBLIC_GROUNDTRUTH_JURY=$NEXT_PUBLIC_GROUNDTRUTH_JURY
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-slim AS run
ARG GT_SOURCE_REVISION=unknown
LABEL org.opencontainers.image.revision=$GT_SOURCE_REVISION
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=build /app/public ./public
COPY --from=build /app/.next ./.next
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/package.json ./package.json

EXPOSE 3000

CMD ["npm", "start"]
