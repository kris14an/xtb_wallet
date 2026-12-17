FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --uid 1000 portfel && mkdir /dane /raporty && chown portfel /dane
COPY app/ /app/
USER portfel
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s --start-period=10s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/zdrowie', timeout=4)"]
CMD ["python", "/app/serwer.py"]
