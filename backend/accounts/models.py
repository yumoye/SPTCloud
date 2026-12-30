from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class CustomUser(AbstractUser):
    cognito_sub = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        help_text="Cognito user sub (unique identifier from Cognito).",
    )
    phone = models.CharField(max_length=20, blank=True)
    full_name = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return self.full_name or self.email or self.username


class Task(models.Model):
    """A computational task submitted through the SQS, Lambda and AWS Batch pathway."""

    task_id = models.CharField(primary_key=True, max_length=64)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_column="user_id",
        related_name="tasks",
    )
    task_type = models.CharField(max_length=50)
    status = models.CharField(max_length=20)
    config_s3_path = models.CharField(max_length=255)
    result_s3_path = models.CharField(max_length=255, null=True, blank=True)
    instance_id = models.CharField(max_length=100, null=True, blank=True)
    created_time = models.DateTimeField(auto_now_add=True)
    started_time = models.DateTimeField(null=True, blank=True)
    finished_time = models.DateTimeField(null=True, blank=True)

    class Meta:
        # A fixed name, because AWS Lambda and AWS Batch write to this table as well.
        db_table = "tasks"

    def __str__(self):
        return f"{self.task_id} ({self.task_type})"
