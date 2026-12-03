FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Where Nest reaches the AI Gateway. Empty = the page's own host on port 8010 (local); set it for a tunnel hostname.
ARG VITE_AI_GATEWAY_URL=""
ENV VITE_AI_GATEWAY_URL=${VITE_AI_GATEWAY_URL}
# Where Nest's thumbs up/down go (Langfuse), and the Langfuse project's public key, which can only add scores. No key =
# no feedback buttons.
ARG VITE_LANGFUSE_URL=""
ARG VITE_LANGFUSE_PUBLIC_KEY=""
ENV VITE_LANGFUSE_URL=${VITE_LANGFUSE_URL} VITE_LANGFUSE_PUBLIC_KEY=${VITE_LANGFUSE_PUBLIC_KEY}
RUN npm run build

FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
