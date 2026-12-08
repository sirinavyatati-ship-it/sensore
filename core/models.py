from django.db import models
from django.contrib.auth.models import User


class Profile(models.Model):
    """Extra info for each user: their role, and (for patients) their clinician."""
    ROLE_CHOICES = [
        ('patient', 'Patient'),
        ('clinician', 'Clinician'),
        ('admin', 'Admin'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    clinician = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='patients',
    )

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class SensorSession(models.Model):
    """One uploaded CSV file = one recording session for one patient."""
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sessions')
    started_at = models.DateTimeField()
    source_file = models.CharField(max_length=255)

    def __str__(self):
        return f"{self.patient.username} - {self.started_at}"


class Frame(models.Model):
    """One 32x32 pressure map at one moment in time."""
    session = models.ForeignKey(SensorSession, on_delete=models.CASCADE, related_name='frames')
    index = models.PositiveIntegerField()
    timestamp = models.DateTimeField()
    data = models.JSONField()                      # list of 1024 values (1-255)
    peak_pressure = models.PositiveSmallIntegerField(default=1)
    contact_area = models.FloatField(default=0)    # % of pixels above 1
    high_pressure_pixels = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"Frame {self.index} @ {self.timestamp}"


class Alert(models.Model):
    """Created when a high-pressure region is detected; reviewed by a clinician."""
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='alerts')
    frame = models.ForeignKey(Frame, on_delete=models.CASCADE, related_name='alerts')
    peak_pressure = models.PositiveSmallIntegerField()
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='reviewed_alerts',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Alert for {self.patient.username} at {self.frame.timestamp}"


class Comment(models.Model):
    """A comment linked to a specific frame (timestamp) of pressure data."""
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    frame = models.ForeignKey(Frame, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='written_comments')
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Comment by {self.author.username} on {self.frame.timestamp}"