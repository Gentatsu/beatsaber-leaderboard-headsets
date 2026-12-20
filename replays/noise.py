#!/usr/bin/env python3
"""BSOR frame parser + high-frequency tracking-noise metric. `noise.py selftest` | `noise.py DIR > out.csv`."""

import collections
import glob
import io
import os
import struct
import sys

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.signal import butter, sosfiltfilt

FINE = 240.0  # Hz, common grid every replay is interpolated onto
BANDS = {"b10_20": (10, 20), "b5_15": (5, 15), "b10_25": (10, 25)}
PARTS = ("head", "left", "right")


def _str(f):
    n = struct.unpack("<i", f.read(4))[0]
    return f.read(n).decode("utf-8", "replace")


def frames(blob):
    """-> (hmd string, time[s], fps, pos[n,3 parts,3] in m). Frames only; notes etc. ignored."""
    f = io.BytesIO(blob)
    magic, ver, z = struct.unpack("<iBB", f.read(6))
    assert magic == 0x442D3D69 and z == 0
    info = [_str(f) for _ in range(13)]
    f.read(4)
    for _ in range(3):
        _str(f)
    f.read(4 + 1 + 4 + 12)
    assert f.read(1) == b"\x01", "frames marker"
    n = struct.unpack("<i", f.read(4))[0]
    a = np.frombuffer(
        f.read(92 * n),
        dtype=np.dtype([("t", "<f4"), ("fps", "<i4"), ("p", "<f4", (3, 7))]),
        count=n,
    )
    return info[7], a["t"].astype(float), a["fps"], a["p"][:, :, :3].astype(float)


def segments(t, gap=0.1):
    """Index slices of strictly increasing time without gaps > `gap` s (pauses, glitches)."""
    cut = np.flatnonzero((np.diff(t) <= 0) | (np.diff(t) > gap)) + 1
    return [s for s in np.split(np.arange(len(t)), cut) if len(s) > FINE // 4]


def metrics(t, pos, rate=FINE, bands=BANDS, still=0.15):
    """Band-limited RMS (mm, 3-D) per part after cubic-spline interpolation onto a `rate` Hz grid; trims 0.5 s edges.
    `still_*`: 10-20 Hz RMS only where that part's <3 Hz speed < `still` m/s (hands at rest: less swing leakage)."""
    acc = collections.defaultdict(lambda: [0.0, 0])
    for s in segments(t):
        g = np.arange(t[s[0]], t[s[-1]], 1 / rate)
        if len(g) < 3 * rate:
            continue
        # part, dim, time; cubic keeps 10-20 Hz nearly unattenuated at 72-120 Hz native rates (linear lost 10-19%)
        x = CubicSpline(t[s], pos[s], axis=0)(g).transpose(1, 2, 0)
        e = slice(int(0.5 * rate), -int(0.5 * rate))
        lp = sosfiltfilt(butter(4, 3, fs=rate, output="sos"), x, axis=-1)
        speed = np.sqrt((np.gradient(lp, 1 / rate, axis=-1) ** 2).sum(1))[:, e]
        for b, (lo, hi) in bands.items():
            sos = butter(4, [lo, min(hi, 0.45 * rate)], "bandpass", fs=rate, output="sos")
            y2 = (sosfiltfilt(sos, x, axis=-1)[..., e] ** 2).sum(1)  # part, time
            for k, p in enumerate(PARTS):
                acc[f"{b}_{p}"][0] += y2[k].sum()
                acc[f"{b}_{p}"][1] += y2.shape[1]
                if b == "b10_20":
                    m = speed[k] < still
                    acc[f"still_{p}"][0] += y2[k, m].sum()
                    acc[f"still_{p}"][1] += m.sum()
    keys = [f"{b}_{p}" for b in bands for p in PARTS] + ([f"still_{p}" for p in PARTS] if "b10_20" in bands else [])
    return {k: 1000 * np.sqrt(acc[k][0] / acc[k][1]) if acc[k][1] > rate else np.nan for k in keys}


def naive(t, pos):
    """Rate-dependent reference: RMS of 2nd difference per native frame (mm)."""
    r = {}
    for k, p in enumerate(PARTS):
        acc = [np.diff(pos[s, k], 2, axis=0) for s in segments(t)]
        acc = np.concatenate(acc) if acc else np.zeros((0, 3))
        r[f"naive_{p}"] = 1000 * np.sqrt((acc**2).sum(1).mean()) if len(acc) else np.nan
    return r


def row(path):
    hmd, t, fps, pos = frames(open(path, "rb").read())
    dt = np.diff(t)
    dt = dt[(dt > 0) & (dt < 0.1)]
    r = dict(
        score=os.path.basename(path).split(".")[0],
        hmd_str=hmd,
        n=len(t),
        fps_med=float(np.median(fps)) if len(fps) else np.nan,
        rec_hz=float(1 / np.median(dt)) if len(dt) else np.nan,
    )
    r.update(metrics(t, pos))
    r.update(
        {
            k.replace("b10_20", "g60").replace("still", "g60still"): v
            for k, v in metrics(t, pos, rate=60.0, bands={"b10_20": (10, 20)}).items()
        }
    )
    r.update(naive(t, pos))
    return r


def selftest():
    """Known 1 mm (3-D RMS) jitter band-limited to 10-20 Hz, sampled at 72/90/120 Hz on top of slow swings."""
    rng = np.random.default_rng(0)
    hi = np.arange(0, 30, 1 / 1200)
    jit = sosfiltfilt(
        butter(4, [10, 20], "bandpass", fs=1200, output="sos"),
        rng.normal(size=(3, len(hi))),
        axis=-1,
    )
    jit *= 0.001 / np.sqrt((jit**2).sum(0).mean())
    for hz in (72, 90, 120):
        t = np.sort(
            np.arange(0.01, 29.99, 1 / hz)
            + rng.uniform(-1e-4, 1e-4, len(np.arange(0.01, 29.99, 1 / hz)))
        )
        slow = 0.3 * np.sin(2 * np.pi * 1.5 * t)[:, None, None] * np.ones((1, 3, 3))
        noise = np.stack([np.interp(t, hi, jit[d]) for d in range(3)], -1)[
            :, None, :
        ] * np.ones((1, 3, 1))
        assert metrics(t, slow)["b10_20_left"] < 0.05, (
            "1.5 Hz motion must not leak into 10-20 Hz"
        )
        got = metrics(t, slow + noise)["b10_20_left"]
        assert 0.85 < metrics(t, noise)["still_left"] < 1.05, "at-rest metric must recover jitter too"
        print(
            f"{hz} Hz sampling: recovered {got:.3f} mm of a true 1.000 mm (naive 2nd diff {naive(t, slow + noise)['naive_left']:.2f} mm)"
        )
        assert 0.75 < got < 1.05
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1] == "selftest":
        selftest()
    else:
        import csv

        rows = []
        for p in sorted(glob.glob(f"{sys.argv[1]}/*.bsor")):
            try:
                rows.append(row(p))
            except Exception as e:
                print(p, e, file=sys.stderr)
        w = csv.DictWriter(sys.stdout, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
