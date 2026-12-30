FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN useradd --system app && mkdir -p /static && chown app /static
USER app

# The command migrates nothing: run "manage.py migrate" yourself when a release needs it.
CMD ["sh", "-c", "python manage.py collectstatic --noinput && exec gunicorn sptcloud.wsgi"]
