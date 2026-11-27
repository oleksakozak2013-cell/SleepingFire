"""Offline test: the map borders survive pack() in build_site.py and unpack() in the page JS.

Input:  the map outlines that build_site.basemap() reads
Output: "OK ..." or the first broken ring.
Run:    python backend/tests/test_pack.py

build_site.basemap() shrinks every land / state-line ring with pack() into integers
[step, dx, dy, ...] (0.001 deg * step, each point the difference from the previous one).
The map page unpacks them with unpack() in JS: x += a[i]; y += a[i+1]; point = [x*k, y*k], k = step/1000.
This test records every ring basemap() gives to pack(), unpacks the result the same way
in Python, and checks that each point moved at most 0.0005 deg (step 1) / 0.05 deg (step 100).
"""
import sys

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

from sleeping_fire.site import map_data as build_site


def unpack(a):
    """Python copy of unpack() in build_site.mapp() (the JS on the map page)."""
    k, out, x, y = a[0] / 1000, [], 0, 0
    for i in range(1, len(a), 2):
        x += a[i]
        y += a[i + 1]
        out.append([x * k, y * k])
    return out


def main():
    seen = []
    real_pack = build_site.pack

    def spy(ring):
        packed = real_pack(ring)
        seen.append((ring, packed))
        return packed

    build_site.pack = spy
    try:
        build_site.basemap()
    finally:
        build_site.pack = real_pack

    if not seen:
        print("FAIL: basemap() packed no rings")
        return 1
    worst = {1: 0.0, 100: 0.0}
    points = 0
    for ring, packed in seen:
        step = packed[0]
        if step not in worst:
            print(f"FAIL: unknown step {step}")
            return 1
        back = unpack(packed)
        if len(back) != len(ring):
            print(f"FAIL: ring of {len(ring)} points came back with {len(back)}")
            return 1
        tol = 0.0005 if step == 1 else 0.05
        for (x, y), (bx, by) in zip(ring, back):
            d = max(abs(x - bx), abs(y - by))
            worst[step] = max(worst[step], d)
            if d > tol + 1e-9:
                print(f"FAIL: point {x},{y} came back as {bx:.4f},{by:.4f} (off {d:.4f} deg, step {step})")
                return 1
        points += len(ring)
    print(f"OK {len(seen)} rings, {points} points; worst shift {worst[1]:.6f} deg (step 1), "
          f"{worst[100]:.6f} deg (step 100)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
