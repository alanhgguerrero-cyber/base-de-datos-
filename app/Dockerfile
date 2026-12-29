FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# entrena la red neuronal al construir la imagen, así el servidor arranca al instante
RUN python -m sistema.modelo
ENV APP_DB=/datos/reportes.db
ENV MALLOC_ARENA_MAX=2
VOLUME /datos
EXPOSE 8000
# los servicios en la nube indican el puerto en $PORT; en tu computadora se usa 8000
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips "*"
