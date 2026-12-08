import csv
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.analysis import analyse_frame
from core.models import Alert, Frame, SensorSession


class Command(BaseCommand):
    help = 'Import a Sensore CSV file (32 rows x 32 columns per frame) for one patient.'

    def add_arguments(self, parser):
        parser.add_argument('csv_file')
        parser.add_argument('--patient', required=True, help='Username of the patient')
        parser.add_argument('--start', required=True, help='Start time, e.g. "2026-12-08 09:00:00"')
        parser.add_argument('--interval', type=float, default=1.0, help='Seconds between frames (default 1)')

    def handle(self, *args, **opts):
        try:
            patient = User.objects.get(username=opts['patient'], profile__role='patient')
        except User.DoesNotExist:
            raise CommandError(f"No patient called '{opts['patient']}'")

        try:
            start = timezone.make_aware(datetime.strptime(opts['start'], '%Y-%m-%d %H:%M:%S'))
        except ValueError:
            raise CommandError('Start must look like "2026-12-08 09:00:00"')

        # Read every row that has 32 numbers; skip blank or header lines
        rows = []
        with open(opts['csv_file'], newline='') as f:
            for line in csv.reader(f):
                cells = [c.strip() for c in line if c.strip() != '']
                if len(cells) != 32:
                    continue
                try:
                    rows.append([int(float(c)) for c in cells])
                except ValueError:
                    continue
        if len(rows) < 32:
            raise CommandError('File does not contain any complete 32x32 frames.')

        frames_count = len(rows) // 32
        alerts_count = 0
        in_high_period = False

        with transaction.atomic():
            session = SensorSession.objects.create(
                patient=patient, started_at=start,
                source_file=opts['csv_file'].split('/')[-1],
            )
            for n in range(frames_count):
                grid = rows[n * 32:(n + 1) * 32]
                values = [max(1, min(255, v)) for row in grid for v in row]
                m = analyse_frame(values)
                frame = Frame.objects.create(
                    session=session,
                    index=n,
                    timestamp=start + timedelta(seconds=n * opts['interval']),
                    data=values,
                    peak_pressure=m['peak_pressure'],
                    contact_area=m['contact_area'],
                    high_pressure_pixels=m['high_pressure_pixels'],
                )
                # One alert at the start of each continuous high-pressure period
                if m['is_high_risk'] and not in_high_period:
                    Alert.objects.create(
                        patient=patient,
                        frame=frame,
                        peak_pressure=m['peak_pressure'],
                        message=f"High-pressure region of {m['largest_region']} pixels detected",
                    )
                    alerts_count += 1
                in_high_period = m['is_high_risk']

        self.stdout.write(self.style.SUCCESS(
            f'Imported {frames_count} frames for {patient.username}; {alerts_count} alert(s) flagged.'
        ))