FROM pgvector/pgvector:0.8.7-pg16-bookworm

RUN apt-get update \
    && apt-get install --yes --no-install-recommends pgbackrest=2.59.3-1.pgdg12+1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY schedule.sh /usr/local/bin/
