# -*- coding: utf-8 -*-
"""record_notes.py SYNTH PRESET_FILE --lo 48 --hi 72 [--shift 0] [--hold 0.5] [--total 1.5] [--out notes]

Record every note from --lo to --hi (the pitches you want to HEAR, as MIDI numbers) of one preset, one wav per
note: <out>/<name>_<note>.wav (48 kHz, stereo, float). The whole set is scaled together so that the loudest
note peaks at -3 dBFS.

--shift is how many semitones the preset sounds above the key that is pressed (see `shift` in survey.py's
CSV; many bass presets are -12). The script presses note - shift, then measures three of the notes and prints
what pitch really came out, so a wrong shift shows up at once.

    python record_notes.py surge "Cute 2.fxp" --shift 12 --lo 72 --hi 96 --hold 0.25 --out notes/hook
"""
import argparse
import os

import numpy as np
import soundfile as sf

import presets as P

SR = P.SR


def midi(f):
    return 69 + 12 * np.log2(max(f, 1e-9) / 440)


def pitch(a, t0=0.08, t1=0.5):
    """(from autocorrelation, lowest strong spectral line), as MIDI numbers"""
    m = a.mean(axis=1)[int(t0 * SR):int(t1 * SR)]
    m = m - m.mean()
    n = len(m)
    sp = np.fft.rfft(m, 2 * n)
    ac = np.fft.irfft(sp * np.conj(sp))[:n]
    hi = int(SR / 20)
    neg = np.nonzero(ac[:hi] < 0)[0]            # skip the hill around lag 0: start after the first dip below zero
    lo = int(neg[0]) if len(neg) else int(SR / 4500)
    f_ac = SR / (lo + int(np.argmax(ac[lo:hi])))
    mag = np.abs(np.fft.rfft(m * np.hanning(n), 8 * n))
    fr = np.fft.rfftfreq(8 * n, 1 / SR)
    ok = (fr > 20) & (mag > mag.max() * 0.3)
    j = int(np.argmax(ok))
    j = j + int(np.argmax(mag[j:j + 40]))
    return midi(f_ac), midi(fr[j])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('synth')
    ap.add_argument('preset')
    ap.add_argument('--lo', type=int, required=True)
    ap.add_argument('--hi', type=int, required=True)
    ap.add_argument('--shift', type=int, default=0)
    ap.add_argument('--hold', type=float, default=0.5)
    ap.add_argument('--total', type=float, default=1.5)
    ap.add_argument('--out', default='notes')
    a = ap.parse_args()

    path = a.preset if os.path.exists(a.preset) else P.find(a.synth, a.preset)
    s = P.load(a.synth, path)
    notes = {n: P.play(s, n - a.shift, a.hold, a.total) for n in range(a.lo, a.hi + 1)}
    gain = 10 ** (-3 / 20) / max(float(np.abs(x).max()) for x in notes.values())
    os.makedirs(a.out, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0].replace(' ', '_')
    for n, x in notes.items():
        sf.write(os.path.join(a.out, '%s_%d.wav' % (name, n)), x * gain, SR, subtype='FLOAT')
    print('%d notes written to %s  (gain %+.1f dB)' % (len(notes), a.out, 20 * np.log10(gain)))
    for n in sorted({a.lo, (a.lo + a.hi) // 2, a.hi}):
        ac, low = pitch(notes[n], 0.08, min(0.5, a.total - 0.1))
        flag = '' if abs(ac - n) < 0.3 or abs(low - n) < 0.3 else '   <-- check --shift'
        print('  wanted %3d   heard %.1f (autocorrelation)  %.1f (lowest strong line)%s' % (n, ac, low, flag))


if __name__ == '__main__':
    main()
