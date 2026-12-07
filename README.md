# headless-presets

Load preset files into software synths **without a DAW and without a GUI**, play notes, and save the audio —
from Python, through [DawDreamer](https://github.com/DBraun/DawDreamer).

Supported now:

| key | synth | preset files |
|---|---|---|
| `vital` | Vital | `*.vital` |
| `surge` | Surge XT | `*.fxp` |
| `podolski` | u-he Podolski | `*.h2p` |
| `tyrell` | u-he TyrellN6 | `*.h2p` |
| `zebralette` | u-he Zebralette 3 | `*.h2p` |

## Why

DawDreamer can host a VST3 synth and render MIDI offline, but its `load_preset` does not accept these preset
files: the call returns and the sound does not change. So scripts are stuck with the init patch.

What does work is `load_state`. This project builds a state file that *contains* the preset, for each of the
synths above. With that you can:

- audition thousands of presets automatically and get a table of what each one actually sounds like
  (level, real pitch, brightness, width, envelope shape) — `survey.py`;
- record a preset note by note, with the real pitch checked — `record_notes.py`;
- drive synths from generative / algorithmic music code, or from an AI agent that cannot click through a GUI.

## Install

```
pip install dawdreamer numpy soundfile
```

You need the synths themselves installed (VST3) and their presets on disk. Nothing from the synth makers is
included here: no plugins, no presets, no audio.

Tested on Windows with DawDreamer 0.9.0. The plugin and preset folders in `presets.py` are the usual Windows
locations; to change them, edit `SYNTHS` or put a `paths.json` next to `presets.py`:

```json
{"surge": {"plugin": "D:/VST3/Surge XT.vst3", "presets": "D:/Surge/patches/**/*.fxp"}}
```

## Use

```python
import presets as P

path = P.find('surge', 'Cute 2.fxp')      # or any full path to a preset file
synth = P.load('surge', path)             # the preset is now in the synth
audio = P.play(synth, note=60, hold=1.0, total=2.0)   # numpy array, frames x 2, 48 kHz
print(P.describe(audio))
```

Check that it works on your machine (plays the default patch and five presets of each synth it finds; the
numbers must differ from line to line):

```
python presets.py
```

Catalogue every preset (about one second each; safe to stop and restart):

```
python survey.py --out catalog.csv
python survey.py surge tyrell --limit 100
```

Record a preset note by note:

```
python record_notes.py surge "Cute 2.fxp" --shift 12 --lo 72 --hi 96 --hold 0.25 --out notes/hook
```

### About `shift`

Many presets do not sound at the pitch of the key that is pressed: basses are often an octave down, some leads
an octave up, some play a fifth or a chord. `survey.py` measures this for every preset (`shift`, two ways).
`record_notes.py` takes `--shift`, presses `note - shift`, and prints what pitch really came out.

Some synths write progress lines to standard output while rendering (u-he prints `HostPlaying changed ...`).
`survey.py` therefore prints its own progress to standard error and its data to the CSV file only.

## How it works

`PluginProcessor.save_state` writes, for a JUCE-wrapped VST3:

```
'VC2!' + uint32 LE length + XML + trailing byte
XML = <VST3PluginState><IComponent>N.chars</IComponent>[<IEditController>N.chars</IEditController>]</VST3PluginState>
```

`N.chars` is JUCE's own base-64 (`MemoryBlock::toBase64Encoding`): the byte count, a dot, then one character
per 6 bits, least significant bit first, alphabet `.A-Za-z0-9+`. `juce_state.py` decodes and encodes it.

Inside `IComponent` each maker keeps its own data. Replacing that data with the preset is all that is needed:

| synth | what is inside the state | what to put there |
|---|---|---|
| Vital | `VstW` header (16 bytes), `CcnK`, uint32 BE size of the rest, `FBCh` …, at byte 172 a uint32 BE length, then JSON | the `.vital` file as it is (it is the same JSON); fix the two sizes |
| Surge XT | `sub3` patch header, patch XML, wavetables | the `.fxp` file from the bytes `sub3` on (drop the fxp header) |
| u-he (TyrellN6, Zebralette 3) | `#pgm=<name>\n` then the preset text | `#pgm=<file name>\n` + the `.h2p` file from `#AM=` on (the `/*@Meta … */` block is not part of it); the same bytes also go into `IEditController` |
| u-he Podolski | as above, with a uint32 LE length in front | as above, with the length in front |

These layouts were found by saving the default state and comparing it with preset files. They are not
documented by the makers and may change with new versions. If a synth stops responding to presets after an
update, run `python juce_state.py <a saved state file>` to look inside and compare again.

Adding another synth usually means: save its default state, decode `IComponent`, find where a preset file's
content sits in it, and write a small `_xxx_bytes` function in `presets.py`.

## Limits

- Windows only so far. Paths and plugin file names differ on macOS and Linux; the state layouts are probably
  the same but this has not been tried.
- One note at a time in the helpers here (`play`). DawDreamer itself can render any MIDI.
- Presets that depend on host tempo, MPE or samples that are not on disk may sound different from the DAW.
- The pitch measurement can be an octave off for sounds with a weak fundamental; `survey.py` gives two
  readings so that disagreements are visible.

## Not affiliated

This is an independent project. Vital, Surge XT, u-he, Podolski, TyrellN6, Zebralette and JUCE are names or
trademarks of their owners. No code, presets or audio from them are included.

## License

MIT. See `LICENSE`.

The code was written with an AI assistant (Claude) under the direction of hyu-man, and tested by rendering and
measuring the audio.

---

## 日本語

シンセのプリセットを、**DAW も画面も使わずに** Python から読み込んで、音を鳴らして wav にする道具です。
[DawDreamer](https://github.com/DBraun/DawDreamer) を使います。

- 対応：Vital（`.vital`）、Surge XT（`.fxp`）、u-he の Podolski・TyrellN6・Zebralette 3（`.h2p`）。
- DawDreamer の `load_preset` は、これらのファイルを渡しても音が変わりません。この道具は、シンセの
  「状態ファイル」の中にプリセットを入れた形を作り、`load_state` で読み込ませます。
- `presets.py`：プリセットを読み込んで 1 音鳴らす。
- `survey.py`：全プリセットを 1 音ずつ鳴らして、音量・実際の高さ・明るさ・広がり・音の形を CSV にする
  （1 個 約 1 秒、止めても続きから）。
- `record_notes.py`：1 つのプリセットを 1 音ずつ録る。押した鍵盤と違う高さで鳴るプリセットが多いので、
  ずれ（`--shift`）を渡し、録ったあとで本当の高さを測って出す。
- シンセ本体・プリセット・音は含みません。Windows で確かめました。
- 状態ファイルの中身は、保存したものとプリセットを見比べて調べたものです。シンセの更新で変わるかも
  しれません。
