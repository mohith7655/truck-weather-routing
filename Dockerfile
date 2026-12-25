# Builds one container that serves both the page and the API.

# Step 1: build the React page
FROM node:24-slim AS page
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Step 2: the Django server, with the finished page next to it
FROM python:3.14-slim
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=page /app/frontend/dist /app/frontend/dist
RUN python -m whitenoise.compress /app/frontend/dist

# One process with several threads, because the weather cache and the limit of one route
# request a second only exist inside one process.
CMD ["sh", "-c", "exec waitress-serve --port=${PORT:-8000} --threads=8 config.wsgi:application"]
