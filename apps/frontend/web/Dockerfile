FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Where Nest reaches the AI Gateway. Empty = the page's own host on port 8010 (local); set it for a tunnel hostname.
ARG VITE_AI_GATEWAY_URL=""
ENV VITE_AI_GATEWAY_URL=${VITE_AI_GATEWAY_URL}
RUN npm run build

FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
