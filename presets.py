# -*- coding: utf-8 -*-
"""Load factory / user preset files into software synths without a DAW, through DawDreamer.

DawDreamer's ``load_preset`` does not take these files. What works is to build a plugin *state* that contains
the preset and ``load_state`` it. This module knows how to do that for:

    vital       Vital            *.vital
    surge       Surge XT         *.fxp
    podolski    u-he Podolski    *.h2p
    tyrell      u-he TyrellN6    *.h2p
    zebralette  u-he Zebralette 3  *.h2p

Example::

    import presets as P
    path = P.find('surge', 'Cute 2.fxp')
    synth = P.load('surge', path)
    audio = P.play(synth, note=60, hold=1.0, total=2.0)   # numpy array, frames x 2

Plugin and preset locations below are the usual Windows ones. Change them in SYNTHS, or put a
``paths.json`` next to this file: {"surge": {"plugin": "...", "presets": "..."}, ...}
"""
import glob
import json
import os
import struct
import tempfile

import dawdreamer as daw
import numpy as np

from juce_state import get_component, set_component

SR = 48000
HOME = os.path.expanduser('~')
VST3 = os.path.join(os.environ.get('CommonProgramFiles', r'C:\Program Files\Common Files'), 'VST3')
UHE = os.path.join(HOME, 'Documents', 'u-he')

SYNTHS = {
    'vital': dict(kind='vital', plugin=os.path.join(VST3, 'Vital.vst3'),
                  presets=os.path.join(HOME, 'Documents', 'Vital', '**', '*.vital')),
    'surge': dict(kind='surge', plugin=os.path.join(VST3, 'Surge Synth Team', 'Surge XT.vst3'),
                  presets=os.path.join(os.environ.get('ProgramData', r'C:\ProgramData'), 'Surge XT', 'patches_*', '**', '*.fxp')),
    'podolski': dict(kind='uhe4', plugin=os.path.join(VST3, 'Podolski(x64).vst3'),
                     presets=os.path.join(UHE, 'Podolski.data', 'Presets', '**', '*.h2p')),
    'tyrell': dict(kind='uhe', plugin=os.path.join(VST3, 'TyrellN6(x64).vst3'),
                   presets=os.path.join(UHE, 'TyrellN6.data', 'Presets', '**', '*.h2p')),
    'zebralette': dict(kind='uhe', plugin=os.path.join(VST3, 'Zebralette3.vst3'),
                       presets=os.path.join(UHE, 'Zebralette3.data', 'Presets', '**', '*.h2p')),
}
_cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'paths.json')
if os.path.exists(_cfg):
    for _k, _v in json.load(open(_cfg, encoding='utf-8')).items():
        SYNTHS.setdefault(_k, {}).update(_v)

engine = daw.RenderEngine(SR, 512)
_tmp = tempfile.mkdtemp(prefix='headless_presets_')
_loaded = {}


def synth(key):
    """-> (DawDreamer processor, its default state as bytes). Loaded once per run."""
    if key not in _loaded:
        s = engine.make_plugin_processor(key, SYNTHS[key]['plugin'])
        f = os.path.join(_tmp, key + '_default.bin')
        s.save_state(f)
        _loaded[key] = (s, open(f, 'rb').read())
    return _loaded[key]


def preset_files(key):
    return sorted(glob.glob(SYNTHS[key]['presets'], recursive=True))


def find(key, file_name):
    hits = [p for p in preset_files(key) if os.path.basename(p) == file_name]
    if not hits:
        raise FileNotFoundError('%s: no preset named %s' % (key, file_name))
    return hits[0]


# ---- what each maker keeps inside the state -------------------------------------------------------------

def _vital_bytes(default_inner, preset):
    # 'VstW' header (16 bytes), 'CcnK', uint32 BE size of the rest, 'FBCh', ..., at byte 172 a uint32 BE
    # length, then the data: the preset itself (JSON text, exactly the .vital file).
    if not (default_inner[:4] == b'VstW' and default_inner[16:20] == b'CcnK' and default_inner[24:28] == b'FBCh'):
        raise ValueError('unexpected Vital state layout')
    new = bytearray(default_inner[:176]) + preset
    new[172:176] = struct.pack('>I', len(preset))
    new[20:24] = struct.pack('>I', len(new) - 24)
    return bytes(new)


def _surge_bytes(default_inner, preset):
    # the state is the .fxp without its fxp header: it starts at 'sub3' (patch header, patch XML, wavetables)
    i = preset.find(b'sub3')
    if preset[:4] != b'CcnK' or i < 0:
        raise ValueError('not a Surge .fxp patch')
    return preset[i:]


def _uhe_bytes(default_inner, preset, name, length_prefix):
    # the state is '#pgm=<name>\n' followed by the .h2p text from '#AM=' on; the /*@Meta ... */ block at the
    # top of the file is not part of it. Podolski puts a uint32 LE length in front.
    i = preset.find(b'#AM=')
    if i < 0:
        raise ValueError('not a u-he .h2p preset')
    inner = b'#pgm=' + name.encode('utf-8', 'replace') + b'\n' + preset[i:]
    return struct.pack('<I', len(inner)) + inner if length_prefix else inner


def state_for(key, preset_path):
    """the bytes of a state file that makes synth `key` sound like the preset file"""
    kind = SYNTHS[key]['kind']
    _, default = synth(key)
    preset = open(preset_path, 'rb').read()
    inner = get_component(default)
    if kind == 'vital':
        new = _vital_bytes(inner, preset)
    elif kind == 'surge':
        new = _surge_bytes(inner, preset)
    elif kind in ('uhe', 'uhe4'):
        new = _uhe_bytes(inner, preset, os.path.basename(preset_path), kind == 'uhe4')
    else:
        raise ValueError('unknown kind ' + kind)
    return set_component(default, new)


def load(key, preset_path):
    """put the preset into the synth; returns the processor"""
    s, _ = synth(key)
    f = os.path.join(_tmp, key + '_state.bin')
    with open(f, 'wb') as fh:
        fh.write(state_for(key, preset_path))
    s.load_state(f)
    return s


def play(processor, note=60, hold=1.0, total=2.0, velocity=100):
    """one note; returns audio as a numpy array (frames x 2)"""
    processor.clear_midi()
    processor.add_midi_note(int(note), int(velocity), 0.05, hold)
    engine.load_graph([(processor, [])])
    engine.render(total)
    return engine.get_audio().T.copy()


def describe(audio):
    pk = float(np.abs(audio).max())
    if pk < 1e-6:
        return 'silent'
    m = audio.mean(axis=1)
    sp = np.abs(np.fft.rfft(m)) ** 2
    fr = np.fft.rfftfreq(len(m), 1 / SR)
    return 'peak %.3f  rms %5.1f dB  centroid %5.0f Hz' % (pk, 10 * np.log10((audio ** 2).mean()), (sp * fr).sum() / sp.sum())


if __name__ == '__main__':
    # self-test: the sound must change with the preset
    import sys
    for key in sys.argv[1:] or list(SYNTHS):
        if not os.path.exists(SYNTHS[key]['plugin']):
            print('== %s: plugin not found, skipped' % key)
            continue
        files = preset_files(key)
        s, _ = synth(key)
        print('== %s  %d presets   default: %s' % (key, len(files), describe(play(s))), flush=True)
        n = len(files)
        for p in [files[i] for i in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1})] if n else []:
            load(key, p)
            print('   %-44s %s' % (os.path.basename(p)[:44], describe(play(s))), flush=True)
