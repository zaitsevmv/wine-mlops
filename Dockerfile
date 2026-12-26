FROM alpine:3.22
RUN apk add --no-cache python3 && mkdir /events && chown 10001:10001 /events
WORKDIR /app
COPY service/ service/
COPY release/ release/
COPY examples/ examples/
ENV HOST=0.0.0.0 PORT=8010 DB_PATH=/events/events.sqlite PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8010
HEALTHCHECK --interval=15s --timeout=3s --retries=3 CMD ["python3","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/health', timeout=2)"]
CMD ["python3","-m","service.api"]
