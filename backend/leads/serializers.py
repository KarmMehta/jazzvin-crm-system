from __future__ import annotations

from rest_framework import serializers

from .models import ActivityLog, Lead, PipelineStage


class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = ("id", "lead", "action", "message", "metadata", "created_at")
        read_only_fields = fields


class LeadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lead
        fields = (
            "id",
            "linkedin_url",
            "full_name",
            "first_name",
            "last_name",
            "job_title",
            "company_name",
            "email",
            "phone",
            "location",
            "enrichment_status",
            "pipeline_stage",
            "whatsapp_status",
            "email_status",
            "last_error",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "enrichment_status",
            "whatsapp_status",
            "email_status",
            "last_error",
            "created_at",
            "updated_at",
        )


class LeadDetailSerializer(LeadSerializer):
    activities = ActivityLogSerializer(many=True, read_only=True)

    class Meta(LeadSerializer.Meta):
        fields = LeadSerializer.Meta.fields + ("activities",)


class PipelineStageUpdateSerializer(serializers.Serializer):
    pipeline_stage = serializers.ChoiceField(choices=PipelineStage.choices)


class CSVUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class EmailOverrideSerializer(serializers.Serializer):
    subject = serializers.CharField(required=False, allow_blank=True)
    body = serializers.CharField(required=False, allow_blank=True)
