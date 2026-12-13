import uuid

from django.db import models


class Provider(models.Model):
    name = models.CharField(max_length=255)
    npi = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return f"{self.name} ({self.npi})"


class Patient(models.Model):
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255)
    mrn = models.CharField(max_length=64, unique=True)
    date_of_birth = models.DateField()

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.mrn})"


class Order(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="orders")
    medication_name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.medication_name} for {self.patient_id} @ {self.created_at}"


class CarePlan(models.Model):
    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_PROCESSING, "Processing"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    history = models.JSONField(default=list)
    payload = models.JSONField(default=dict)
    care_plan = models.JSONField(null=True, blank=True)
    error = models.TextField(null=True, blank=True)
    queued_at = models.DateTimeField(null=True, blank=True)
    manual_retry_count = models.PositiveIntegerField(default=0)
    last_manual_retry_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

class WorkflowMeasurement(models.Model):
    """Optional, replaceable human-time observation; never changes job state."""
    care_plan = models.OneToOneField(CarePlan, on_delete=models.CASCADE, related_name="measurement")
    baseline_seconds = models.PositiveIntegerField(null=True, blank=True)
    review_seconds = models.PositiveIntegerField(null=True, blank=True)
    correction_seconds = models.PositiveIntegerField(null=True, blank=True)
    comparable = models.BooleanField(default=False)
    synthetic = models.BooleanField(default=False)
    reviewed_generation_id = models.PositiveBigIntegerField(null=True, blank=True)
    disposition = models.CharField(max_length=32, null=True, blank=True, choices=[
        ("accepted", "Accepted"), ("accepted_with_corrections", "Accepted with corrections"),
        ("rejected", "Rejected"),
    ])
    updated_at = models.DateTimeField(auto_now=True)


class GenerationTiming(models.Model):
    """One observation per invocation, including failures; no retry ownership."""
    care_plan = models.ForeignKey(CarePlan, on_delete=models.CASCADE, related_name="generation_timings")
    started_at = models.DateTimeField()
    elapsed_seconds = models.FloatField(null=True)
