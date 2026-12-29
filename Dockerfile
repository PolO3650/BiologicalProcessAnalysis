# Slim for a less heavy image, and 3.12 as it is the version used in the .venv, extracted with python --version.
FROM python:3.12-slim
WORKDIR /project
COPY requirements.txt .
RUN pip install -r requirements.txt
# Thanks to .dockerignore, .env, .venv and other files don't get included here.
COPY . .
CMD ["fastapi", "run", "app/main.py"]