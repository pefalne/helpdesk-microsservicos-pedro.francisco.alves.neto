# Construído a partir da raiz do repositório (precisa da pasta servicos/comum)
FROM python:3.12-slim
RUN useradd --create-home --uid 10001 helpdesk
WORKDIR /srv
COPY servicos/usuarios/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY servicos/comum /tmp/comum
RUN pip install --no-cache-dir /tmp/comum && rm -rf /tmp/comum
COPY servicos/usuarios/app ./app
USER helpdesk
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/saude', timeout=2)"
# --forwarded-allow-ips: confia no X-Forwarded-For do gateway (rede interna) para o limite de login por endereço
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
