"""ONE FIRE = ONE PLACE: merge touching burning 10 km cells

What: NASA often sees one fire in two or three touching 0.1 degree cells. To count fires
  honestly, touching cells (on any day) are merged into one place.
Input: lists of burning cells (from the caught-live log or from caught_chance.py)
Output: the merged places / how many there are
Run: not run by itself, site/build.py and research/caught_chance.py import it
"""
import numpy as np


def sites(fires):
    """Touching burning cells become one fire, represented by the cell seen first.
    fires = [{"cell": (x, y), "t": time seen, ...}, ...]"""
    left, out = {f["cell"]: f for f in fires}, []
    while left:
        group = [left.popitem()[1]]
        for f in group:  # grows while we walk it
            x, y = f["cell"]
            for a in (x - 1, x, x + 1):
                for b in (y - 1, y, y + 1):
                    if (a, b) in left:
                        group.append(left.pop((a, b)))
        out.append(min(group, key=lambda f: (f["t"], f["cell"])))
    return out


def caught_places(log):
    """Places in the caught-live log: the same or touching 0.1 degree cells, on any day, are one place."""
    cells = {}
    for c in log:  # c = [lat, lon, power, seen at, ...]
        key = (int(np.floor(c[1] * 10)), int(np.floor(c[0] * 10)))
        cells[key] = min(cells.get(key, c[3]), c[3])
    return len(sites([dict(cell=k, t=t) for k, t in cells.items()]))
