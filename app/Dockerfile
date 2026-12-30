FROM python:3.12-slim
WORKDIR /app
# el sistema corre con un usuario sin privilegios: si alguien lograra entrar, no manda en el servidor
RUN useradd --system --user-group --uid 990 --home-dir /app --shell /usr/sbin/nologin reportes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# entrena la red neuronal al construir la imagen, así el servidor arranca al instante
RUN python -m sistema.modelo && chown -R reportes /app/datos && chmod 755 arranque.sh
ENV APP_DB=/datos/reportes.db
ENV MALLOC_ARENA_MAX=2
VOLUME /datos
EXPOSE 8000
# los servicios en la nube indican el puerto en $PORT; en tu computadora se usa 8000
ENTRYPOINT ["./arranque.sh"]
