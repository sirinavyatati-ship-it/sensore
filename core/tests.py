import io
import os
import tempfile

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .analysis import analyse_frame
from .models import Alert, Comment, Frame, Profile, SensorSession

PASSWORD = 'TestPass123!'


def make_user(username, role, clinician=None):
    user = User.objects.create_user(username=username, password=PASSWORD)
    Profile.objects.create(user=user, role=role, clinician=clinician)
    return user


def blank_frame():
    return [1] * 1024


def frame_with_block(value, size, top=10, left=10):
    """A frame with a square block of pressure; everything else is 1 (no force)."""
    values = blank_frame()
    for r in range(top, top + size):
        for c in range(left, left + size):
            values[r * 32 + c] = value
    return values


class AnalysisTests(TestCase):
    """Requirement 3: identify high-pressure regions."""

    def test_empty_frame_is_not_high_risk(self):
        m = analyse_frame(blank_frame())
        self.assertEqual(m['peak_pressure'], 1)
        self.assertEqual(m['contact_area'], 0)
        self.assertFalse(m['is_high_risk'])

    def test_large_high_pressure_region_is_flagged(self):
        m = analyse_frame(frame_with_block(240, 5))          # 25 pixels
        self.assertTrue(m['is_high_risk'])
        self.assertEqual(m['largest_region'], 25)

    def test_small_spot_is_ignored_as_noise(self):
        m = analyse_frame(frame_with_block(240, 2))          # 4 pixels
        self.assertFalse(m['is_high_risk'])
        self.assertEqual(m['high_pressure_pixels'], 0)

    def test_moderate_pressure_is_not_flagged(self):
        m = analyse_frame(frame_with_block(150, 8))
        self.assertFalse(m['is_high_risk'])
        self.assertEqual(m['peak_pressure'], 150)


class LoginAndRoleTests(TestCase):
    """Requirement 2: three user types with the right access."""

    def setUp(self):
        self.admin = User.objects.create_superuser('admin1', 'a@example.com', PASSWORD)
        self.clinician = make_user('clin', 'clinician')
        self.patient = make_user('pat', 'patient', clinician=self.clinician)
        self.other_patient = make_user('pat2', 'patient')

    def test_login_page_loads(self):
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)

    def test_wrong_password_is_rejected(self):
        r = self.client.post(reverse('login'), {'username': 'pat', 'password': 'wrong'})
        self.assertContains(r, 'Incorrect username or password')

    def test_not_logged_in_redirects_to_login(self):
        r = self.client.get(reverse('patient_dashboard'))
        self.assertRedirects(r, reverse('login') + '?next=' + reverse('patient_dashboard'))

    def test_each_role_goes_to_its_own_dashboard(self):
        for user, page in [(self.admin, 'admin_dashboard'),
                           (self.clinician, 'clinician_dashboard'),
                           (self.patient, 'patient_dashboard')]:
            self.client.force_login(user)
            self.assertRedirects(self.client.get(reverse('home')), reverse(page))

    def test_patient_cannot_open_clinician_page(self):
        self.client.force_login(self.patient)
        self.assertEqual(self.client.get(reverse('clinician_dashboard')).status_code, 403)

    def test_patient_cannot_open_admin_page(self):
        self.client.force_login(self.patient)
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 403)

    def test_clinician_sees_only_assigned_patients(self):
        self.client.force_login(self.clinician)
        r = self.client.get(reverse('clinician_dashboard'))
        listed = [row['patient'] for row in r.context['rows']]
        self.assertIn(self.patient, listed)
        self.assertNotIn(self.other_patient, listed)

    def test_clinician_cannot_open_unassigned_patient(self):
        self.client.force_login(self.clinician)
        r = self.client.get(reverse('clinician_patient', args=[self.other_patient.id]))
        self.assertEqual(r.status_code, 404)

    def test_admin_can_create_patient_account(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('admin_dashboard'), {
            'username': 'newpatient', 'first_name': 'New', 'last_name': 'Patient',
            'password1': 'Sensore2026!', 'password2': 'Sensore2026!',
            'role': 'patient', 'clinician': self.clinician.id,
        })
        self.assertRedirects(r, reverse('admin_dashboard'))
        profile = Profile.objects.get(user__username='newpatient')
        self.assertEqual(profile.role, 'patient')
        self.assertEqual(profile.clinician, self.clinician)


class DashboardDataTests(TestCase):
    """Requirements 3 and 4: alerts, clinician review and comments."""

    def setUp(self):
        self.clinician = make_user('clin', 'clinician')
        self.patient = make_user('pat', 'patient', clinician=self.clinician)
        session = SensorSession.objects.create(
            patient=self.patient, started_at=timezone.now(), source_file='test.csv')
        self.frame = Frame.objects.create(
            session=session, index=0, timestamp=timezone.now(),
            data=frame_with_block(240, 5), peak_pressure=240,
            contact_area=2.4, high_pressure_pixels=25)
        self.alert = Alert.objects.create(
            patient=self.patient, frame=self.frame, peak_pressure=240, message='test')

    def test_dashboard_shows_alert_banner(self):
        self.client.force_login(self.patient)
        r = self.client.get(reverse('patient_dashboard'))
        self.assertContains(r, '1 high-pressure period detected')

    def test_patient_can_comment_on_a_frame(self):
        self.client.force_login(self.patient)
        url = reverse('patient_dashboard') + f'?frame={self.frame.id}'
        self.client.post(url, {'text': 'Sore on left side'})
        comment = Comment.objects.get()
        self.assertEqual(comment.frame, self.frame)
        self.assertEqual(comment.author, self.patient)
        self.assertEqual(comment.text, 'Sore on left side')

    def test_empty_comment_is_rejected(self):
        self.client.force_login(self.patient)
        self.client.post(reverse('patient_dashboard'), {'text': ''})
        self.assertEqual(Comment.objects.count(), 0)

    def test_clinician_can_mark_alert_reviewed(self):
        self.client.force_login(self.clinician)
        self.client.post(reverse('review_alert', args=[self.alert.id]))
        self.alert.refresh_from_db()
        self.assertTrue(self.alert.reviewed)
        self.assertEqual(self.alert.reviewed_by, self.clinician)

    def test_patient_cannot_review_alert(self):
        self.client.force_login(self.patient)
        r = self.client.post(reverse('review_alert', args=[self.alert.id]))
        self.assertEqual(r.status_code, 403)
        self.alert.refresh_from_db()
        self.assertFalse(self.alert.reviewed)


class ImportCommandTests(TestCase):
    """Requirement 1: time-ordered data stored per user."""

    def write_csv(self, frames):
        f = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False)
        for values in frames:
            for r in range(32):
                f.write(','.join(str(v) for v in values[r * 32:(r + 1) * 32]) + '\n')
        f.close()
        self.addCleanup(os.remove, f.name)
        return f.name

    def test_import_creates_frames_and_one_alert_per_high_period(self):
        make_user('pat', 'patient')
        path = self.write_csv([blank_frame(), frame_with_block(240, 5),
                               frame_with_block(240, 5), blank_frame()])
        call_command('import_pressure', path, patient='pat',
                     start='2026-12-08 09:00:00', stdout=io.StringIO())
        self.assertEqual(Frame.objects.count(), 4)
        self.assertEqual(Alert.objects.count(), 1)
        times = list(Frame.objects.values_list('timestamp', flat=True))
        self.assertEqual(times, sorted(times))

    def test_import_unknown_patient_fails(self):
        path = self.write_csv([blank_frame()])
        with self.assertRaises(CommandError):
            call_command('import_pressure', path, patient='nobody',
                         start='2026-12-08 09:00:00', stdout=io.StringIO())