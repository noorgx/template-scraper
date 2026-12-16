FROM node:24-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.29-alpine
COPY templates /etc/nginx/templates
ENV API_UPSTREAM=http://api:8000
COPY --from=build /web/dist /usr/share/nginx/html
