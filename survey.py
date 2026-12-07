# -*- coding: utf-8 -*-
"""survey.py [synth ...] [--limit N] [--out catalog.csv]

Play one note (C4, held 1.5 s) on every preset of the given synths and write one line per preset to a CSV.
A run can be stopped and started again: presets already in the file are skipped.

Columns
    synth, category, name, path
    peak, rms         level of the rendered note
    shift, shift_ac   sounding pitch minus asked pitch, in semitones: from the lowest strong line of the
                      spectrum, and from autocorrelation. When the two agree on a whole number, the preset
                      plays a clear pitch that many semitones away from the key (often -12 or +12).
    centroid, width   spectral centroid (Hz); side / mid level (dB): higher = wider
    b0..b5            share of energy (%) below 60 Hz, 60-150, 150-500, 500-2500, 2500-6000, above 6000
    attack, body, late, tail   level (dB) at 50-100 ms, 0.4-0.7 s, 1.3-1.6 s (still held), 1.9-2.4 s (released)
"""
import csv
import os
import re
import sys
import time

import numpy as np

import presets as P

SR = P.SR
EDGES = [0, 60, 150, 500, 2500, 6000, 24000]
HEAD = ['synth', 'category', 'name', 'path', 'peak', 'rms', 'shift', 'shift_ac', 'centroid', 'width',
        'b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'attack', 'body', 'late', 'tail']


def midi(f):
    return 69 + 12 * np.log2(max(f, 1e-9) / 440)


def category(key, path):
    """u-he presets carry a Categories line; for the others the folder name is the category"""
    if P.SYNTHS[key]['kind'].startswith('uhe'):
        try:
            head = open(path, 'rb').read(900).decode('utf-8', 'replace')
            m = re.search(r"Categories:\s*'([^']*)'", head)
            if m:
                return m.group(1)
        except OSError:
            pass
    return os.path.basename(os.path.dirname(path))


def measure(a):
    m = a.mean(axis=1)
    pk = float(np.abs(a).max())
    if pk < 1e-5:
        return None
    seg = m[int(0.12 * SR):int(0.62 * SR)]
    seg = seg - seg.mean()
    n = len(seg)
    sp = np.fft.rfft(seg, 2 * n)
    ac = np.fft.irfft(sp * np.conj(sp))[:n]
    hi = int(SR / 20)
    neg = np.nonzero(ac[:hi] < 0)[0]            # skip the hill around lag 0: start after the first dip below zero
    lo = int(neg[0]) if len(neg) else int(SR / 4500)
    f_ac = SR / (lo + int(np.argmax(ac[lo:hi])))
    mag = np.abs(np.fft.rfft(seg * np.hanning(n), 8 * n))
    fr = np.fft.rfftfreq(8 * n, 1 / SR)
    ok = (fr > 20) & (mag > mag.max() * 0.3)
    j = int(np.argmax(ok))
    j = j + int(np.argmax(mag[j:j + 40]))
    body = m[int(0.1 * SR):int(1.6 * SR)]
    p2 = np.abs(np.fft.rfft(body)) ** 2
    f2 = np.fft.rfftfreq(len(body), 1 / SR)
    tot = max(p2.sum(), 1e-20)
    sh = [100 * p2[(f2 >= x) & (f2 < y)].sum() / tot for x, y in zip(EDGES[:-1], EDGES[1:])]
    side = (a[:, 0] - a[:, 1]) / 2

    def lv(t0, t1):
        return 10 * np.log10((m[int(t0 * SR):int(t1 * SR)] ** 2).mean() + 1e-12)

    return [round(pk, 3), round(10 * np.log10((a ** 2).mean() + 1e-12), 1), round(midi(fr[j]) - 60, 2), round(midi(f_ac) - 60, 2),
            int((p2 * f2).sum() / tot), round(10 * np.log10(((side ** 2).mean() + 1e-12) / ((m ** 2).mean() + 1e-12)), 1)] + \
           [round(v) for v in sh] + [round(lv(0.05, 0.1)), round(lv(0.4, 0.7)), round(lv(1.3, 1.6)), round(lv(1.9, 2.4))]


def main():
    argv = sys.argv[1:]
    keys = [a for a in argv if a in P.SYNTHS] or [k for k in P.SYNTHS if os.path.exists(P.SYNTHS[k]['plugin'])]
    limit = int(argv[argv.index('--limit') + 1]) if '--limit' in argv else None
    out = argv[argv.index('--out') + 1] if '--out' in argv else 'catalog.csv'
    done = set()
    if os.path.exists(out):
        with open(out, newline='', encoding='utf-8') as f:
            done = {r['path'] for r in csv.DictReader(f)}
    new = not os.path.exists(out)
    with open(out, 'a', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        if new:
            w.writerow(HEAD)
        for key in keys:
            files = [p for p in P.preset_files(key) if p not in done]
            if limit:
                files = files[:limit]
            t0 = time.time()
            for i, p in enumerate(files):
                try:
                    row = measure(P.play(P.load(key, p), 60, 1.5, 2.6)) or (['silent'] + [''] * 15)
                except Exception as e:  # one bad preset must not stop the run
                    row = ['failed: ' + repr(e)[:60]] + [''] * 15
                w.writerow([key, category(key, p), os.path.splitext(os.path.basename(p))[0], p] + row)
                f.flush()
                if (i + 1) % 50 == 0 or i + 1 == len(files):
                    el = time.time() - t0
                    print('%s %d/%d  %.2f s each  about %.0f min left' % (key, i + 1, len(files), el / (i + 1), el / (i + 1) * (len(files) - i - 1) / 60), file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
