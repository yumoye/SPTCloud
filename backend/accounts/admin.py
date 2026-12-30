from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, Task


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "full_name", "is_staff")
    fieldsets = (*UserAdmin.fieldsets, ("Profile", {"fields": ("full_name", "phone")}))


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("task_id", "task_type", "status", "user", "created_time")
    list_filter = ("task_type", "status")
