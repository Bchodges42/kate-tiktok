"""Still, designed backgrounds shared by gallery.py and pages.py. In a config:

    "background": "#F3ECDD"                                      one flat colour
    "background": {"stops": [[0, "#1B1B45"], [1, "#E58AA0"]],    a smooth top-to-bottom gradient, plus optionally
                   "glow":    {"color": "#FFF6F2", "strength": 0.6},   a soft pool of light in the middle
                   "gingham": {"color": "#F6A6BC", "cell": 90, "strength": 0.4}}   woven check
"""
import numpy as np

from moodboard import hex_rgb


def designed(spec, W, H):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ys = [s[0] * (H - 1) for s in spec["stops"]]
    cols = np.array([hex_rgb(s[1]) for s in spec["stops"]], np.float32)
    out = np.stack([np.interp(yy, ys, cols[:, c]) for c in range(3)], 2).astype(np.float32)
    if "gingham" in spec:
        g = spec["gingham"]
        c, off = g["cell"], (W / 2) % (2 * g["cell"]) - g["cell"] / 2  # a stripe is centred on the screen
        a = (((xx - off) // c) % 2 + ((yy - off) // c) % 2)[..., None] / 2 * g["strength"]
        out = out * (1 - a) + np.array(hex_rgb(g["color"]), np.float32) * a
    if "glow" in spec:
        g = spec["glow"]
        r2 = ((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.5)) ** 2
        a = np.exp(-1.5 * r2)[..., None] * g["strength"]
        out = out * (1 - a) + np.array(hex_rgb(g["color"]), np.float32) * a
    return out
