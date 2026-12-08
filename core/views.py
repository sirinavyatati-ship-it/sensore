from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CommentForm, CreateUserForm
from .models import Alert, Comment, Frame, Profile


def get_role(user):
    """Return 'admin', 'clinician', 'patient' or None for a logged-in user."""
    if user.is_superuser:
        return 'admin'
    profile = getattr(user, 'profile', None)
    return profile.role if profile else None


def role_required(*roles):
    """Decorator: only allow users whose role is in `roles`."""
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            if get_role(request.user) not in roles:
                return HttpResponseForbidden('You do not have permission to view this page.')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


@login_required
def home(request):
    """After login, send each user to the dashboard for their role."""
    role = get_role(request.user)
    if role == 'admin':
        return redirect('admin_dashboard')
    if role == 'clinician':
        return redirect('clinician_dashboard')
    if role == 'patient':
        return redirect('patient_dashboard')
    return HttpResponseForbidden('Your account has no role. Please contact the administrator.')


@role_required('admin')
def admin_dashboard(request):
    """Admin: create patient/clinician accounts and see all users."""
    if request.method == 'POST':
        form = CreateUserForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f"Account '{user.username}' created.")
            return redirect('admin_dashboard')
    else:
        form = CreateUserForm()
    profiles = Profile.objects.select_related('user', 'clinician').order_by('role', 'user__username')
    return render(request, 'core/admin_dashboard.html', {'form': form, 'profiles': profiles})


def _pressure_dashboard(request, patient, is_clinician):
    """Shared heat-map dashboard used by both patients and clinicians."""
    frames = Frame.objects.filter(session__patient=patient).order_by('timestamp')
    frame_list = list(frames.values('id', 'timestamp', 'peak_pressure'))

    frame = None
    frame_id = request.GET.get('frame')
    if frame_id:
        frame = frames.filter(id=frame_id).first()
    if frame is None:
        frame = frames.last()

    if request.method == 'POST' and frame is not None:
        form = CommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.patient = patient
            comment.frame = frame
            comment.author = request.user
            comment.save()
            messages.success(request, 'Comment saved for this moment.')
            return redirect(f'{request.path}?frame={frame.id}')
    else:
        form = CommentForm()

    ids = [f['id'] for f in frame_list]
    position = ids.index(frame.id) if frame else 0

    # Chart data: at most ~300 points so the page stays fast
    step = max(1, len(frame_list) // 300)
    chart = [
        {'t': f['timestamp'].strftime('%d/%m %H:%M:%S'), 'peak': f['peak_pressure']}
        for f in frame_list[::step]
    ]

    context = {
        'patient': patient,
        'is_clinician': is_clinician,
        'frame': frame,
        'frame_data': frame.data if frame else [],
        'frame_ids': ids,
        'position': position,
        'chart': chart,
        'alerts': Alert.objects.filter(patient=patient).select_related('frame').order_by('-frame__timestamp')[:20],
        'unreviewed_count': Alert.objects.filter(patient=patient, reviewed=False).count(),
        'comments': Comment.objects.filter(patient=patient).select_related('frame', 'author').order_by('-created_at')[:20],
        'form': form,
    }
    return render(request, 'core/patient_dashboard.html', context)


@role_required('patient')
def patient_dashboard(request):
    """Patient: their own heat map, alerts and comments."""
    return _pressure_dashboard(request, request.user, is_clinician=False)


@role_required('clinician')
def clinician_dashboard(request):
    """Clinician: list of the patients assigned to them."""
    patients = User.objects.filter(profile__role='patient', profile__clinician=request.user).order_by('username')
    rows = [
        {'patient': p, 'unreviewed': Alert.objects.filter(patient=p, reviewed=False).count()}
        for p in patients
    ]
    return render(request, 'core/clinician_dashboard.html', {'rows': rows})


@role_required('clinician')
def clinician_patient(request, patient_id):
    """Clinician: view one assigned patient's dashboard (404 if not assigned)."""
    patient = get_object_or_404(User, id=patient_id, profile__role='patient', profile__clinician=request.user)
    return _pressure_dashboard(request, patient, is_clinician=True)


@require_POST
@role_required('clinician')
def review_alert(request, alert_id):
    """Clinician marks a flagged period as reviewed."""
    alert = get_object_or_404(Alert, id=alert_id, patient__profile__clinician=request.user)
    alert.reviewed = True
    alert.reviewed_by = request.user
    alert.reviewed_at = timezone.now()
    alert.save()
    messages.success(request, 'Alert marked as reviewed.')
    return redirect('clinician_patient', patient_id=alert.patient_id)