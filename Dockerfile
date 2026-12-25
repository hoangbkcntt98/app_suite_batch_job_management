FROM node:22-bookworm-slim
WORKDIR /app

RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 python3-venv \
  && rm -rf /var/lib/apt/lists/*

COPY package*.json ./
RUN npm ci

COPY . .
RUN python3 -m venv jobs/app-tools/.venv \
  && jobs/app-tools/.venv/bin/pip install --no-cache-dir \
    -r jobs/app-tools/python/requirements.txt -r jobs/requirements/manga_crawler_requirements.txt
RUN DATABASE_URL=postgresql://build:build@localhost:5432/build?schema=app_suite npm run build

ENV NODE_ENV=production
EXPOSE 3000
CMD ["npm", "start"]
