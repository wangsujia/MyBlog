# Multi-stage Dockerfile for deploying either public or internal build
# Usage:
#   docker build --build-arg TARGET=internal -f deploy/Dockerfile -t myblog-internal .
#   docker run -d -p 8080:80 myblog-internal

FROM python:3.11-alpine AS builder
ARG TARGET=public
WORKDIR /app
COPY blog.config.json build.py ./
COPY content ./content
COPY static ./static
RUN python3 build.py --target ${TARGET}

FROM nginx:1.27-alpine
ARG TARGET=public
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist/${TARGET} /usr/share/nginx/html
EXPOSE 80
