FROM node:22-bookworm-slim
WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN DATABASE_URL=postgresql://build:build@localhost:5432/build?schema=app_suite npm run build

ENV NODE_ENV=production
EXPOSE 3000
CMD ["npm", "start"]
