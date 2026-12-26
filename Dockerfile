FROM node:22-bookworm-slim
WORKDIR /app

RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 python3-venv \
  && rm -rf /var/lib/apt/lists/*

COPY package*.json ./
RUN npm ci

ENV BATCH_JOB_PYTHON=/opt/batch-venv/bin/python
COPY jobs/ jobs/
RUN python3 -m venv /opt/batch-venv \
  && set -- -r jobs/app-tools/python/requirements.txt \
  && for manifest in jobs/*/*_requirements.txt; do set -- "$@" -r "$manifest"; done \
  && /opt/batch-venv/bin/pip install --no-cache-dir "$@"

COPY . .
RUN DATABASE_URL=postgresql://build:build@localhost:5432/build?schema=app_suite npm run build

ENV NODE_ENV=production
EXPOSE 3000
CMD ["npm", "start"]
