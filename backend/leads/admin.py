from django.contrib import admin

from .models import ActivityLog, Lead


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "full_name",
        "company_name",
        "email",
        "phone",
        "pipeline_stage",
        "enrichment_status",
        "whatsapp_status",
        "email_status",
        "created_at",
    )
    list_filter = (
        "pipeline_stage",
        "enrichment_status",
        "whatsapp_status",
        "email_status",
    )
    search_fields = ("linkedin_url", "full_name", "email", "company_name")
    readonly_fields = ("created_at", "updated_at", "enrichment_raw")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("id", "lead", "action", "created_at")
    list_filter = ("action",)
    search_fields = ("lead__full_name", "lead__linkedin_url", "message")
    readonly_fields = ("created_at",)
