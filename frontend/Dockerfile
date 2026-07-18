# Build stage
FROM node:20-alpine AS builder

WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
# Vite bakes env vars at build time — pass them as build args with empty defaults
# so API calls route through the nginx proxy on port 80
ARG VITE_API_URL=""
ARG VITE_WS_URL="/api/v1/signals/ws"
ARG VITE_SYMBOLS="BTCUSDT,ETHUSDT,SOLUSDT"
ARG VITE_PORTFOLIO_URL=""
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_WS_URL=$VITE_WS_URL
ENV VITE_SYMBOLS=$VITE_SYMBOLS
ENV VITE_PORTFOLIO_URL=$VITE_PORTFOLIO_URL
RUN npm run build

# Production stage — serve with nginx
FROM nginx:1.27-alpine

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
