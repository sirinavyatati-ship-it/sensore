"""
Pressure map analysis for Sensore.

Each frame is a 32x32 grid of values from 1 (no force) to 255 (saturated),
stored as a flat list of 1024 numbers (row by row).
"""

GRID = 32
CONTACT_THRESHOLD = 10          # above this a pixel counts as "in contact"
HIGH_PRESSURE_THRESHOLD = 180   # at or above this a pixel is "high pressure"
MIN_REGION_SIZE = 10            # ignore high-pressure spots smaller than this (noise)


def high_pressure_regions(values):
    """Group touching high-pressure pixels into regions (flood fill).
    Returns a list of regions; each region is a list of pixel indexes."""
    high = {i for i, v in enumerate(values) if v >= HIGH_PRESSURE_THRESHOLD}
    seen = set()
    regions = []
    for start in high:
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        region = []
        while stack:
            i = stack.pop()
            region.append(i)
            row, col = divmod(i, GRID)
            for r, c in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
                if 0 <= r < GRID and 0 <= c < GRID:
                    j = r * GRID + c
                    if j in high and j not in seen:
                        seen.add(j)
                        stack.append(j)
        regions.append(region)
    return regions


def analyse_frame(values):
    """Return the key metrics for one frame."""
    regions = [r for r in high_pressure_regions(values) if len(r) >= MIN_REGION_SIZE]
    largest = max((len(r) for r in regions), default=0)
    contact = sum(1 for v in values if v > CONTACT_THRESHOLD)
    return {
        'peak_pressure': max(values),
        'contact_area': round(contact / len(values) * 100, 1),
        'high_pressure_pixels': sum(len(r) for r in regions),
        'largest_region': largest,
        'is_high_risk': largest >= MIN_REGION_SIZE,
    }