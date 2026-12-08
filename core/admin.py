from django.contrib import admin
from .models import Profile, SensorSession, Frame, Alert, Comment


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'clinician')
    list_filter = ('role',)


@admin.register(SensorSession)
class SensorSessionAdmin(admin.ModelAdmin):
    list_display = ('patient', 'started_at', 'source_file')


@admin.register(Frame)
class FrameAdmin(admin.ModelAdmin):
    list_display = ('session', 'index', 'timestamp', 'peak_pressure', 'contact_area')
    exclude = ('data',)


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ('patient', 'frame', 'peak_pressure', 'reviewed', 'created_at')
    list_filter = ('reviewed',)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('patient', 'author', 'frame', 'created_at')