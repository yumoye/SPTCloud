import os

bind = "0.0.0.0:8000"
# Requests mostly wait for AWS, so threads serve them better than extra processes.
workers = int(os.getenv("GUNICORN_WORKERS", "2"))
threads = int(os.getenv("GUNICORN_THREADS", "16"))
# Longer than the slowest remote call (rendering a video, 60 s).
timeout = 90
accesslog = "-"
