"""
Generate a sample Sensore CSV file for testing.

Format follows the Graphene Trace case study: each frame is 32 rows x 32
columns, values 1-255 (1 = no force, 255 = saturated). Frames follow one
another in time order.

The data simulates a seated wheelchair user: two pressure points under the
sit bones and lighter pressure under the thighs. Two periods of sustained
high pressure are included so the alert system can be tested.
"""
import csv
import math
import random
from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Generate a sample 32x32 pressure-map CSV file for testing.'

    def add_arguments(self, parser):
        parser.add_argument('--frames', type=int, default=600, help='Number of frames (default 600)')
        parser.add_argument('--out', default='sample_data/patient1_sample.csv')
        parser.add_argument('--seed', type=int, default=42, help='Random seed so results repeat')

    def handle(self, *args, **opts):
        rng = random.Random(opts['seed'])
        high_periods = [(150, 210), (400, 450)]   # frames with dangerous pressure
        out = Path(opts['out'])
        out.parent.mkdir(parents=True, exist_ok=True)

        with open(out, 'w', newline='') as f:
            writer = csv.writer(f)
            for n in range(opts['frames']):
                high = any(a <= n < b for a, b in high_periods)
                strength = 235 if high else 150 + 10 * math.sin(n / 30)
                shift = rng.choice([-1, 0, 0, 1])          # small movements
                for r in range(32):
                    row = []
                    for c in range(32):
                        v = 1.0
                        # two sit-bone pressure points
                        for cr, cc in ((21, 10 + shift), (21, 21 + shift)):
                            v += strength * math.exp(-((r - cr) ** 2 + (c - cc) ** 2) / 18)
                        # thighs: wider, lighter pressure
                        for cr, cc in ((8, 10), (8, 21)):
                            v += 70 * math.exp(-((r - cr) ** 2 + (c - cc) ** 2) / 50)
                        if v > 10:
                            v += rng.uniform(-4, 4)          # sensor noise
                        row.append(int(max(1, min(255, round(v)))))
                    writer.writerow(row)

        self.stdout.write(self.style.SUCCESS(f"Wrote {opts['frames']} frames to {out}"))