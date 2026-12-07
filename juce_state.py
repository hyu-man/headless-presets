# -*- coding: utf-8 -*-
"""Read and write the plugin state files that DawDreamer saves for VST3 plugins built with JUCE.

A state file written by ``PluginProcessor.save_state`` looks like this::

    b'VC2!' + <uint32 little-endian: length of the XML> + XML + <trailing byte(s)>

and the XML is::

    <?xml ...?> <VST3PluginState><IComponent>N.chars</IComponent>[<IEditController>N.chars</IEditController>]</VST3PluginState>

``N.chars`` is JUCE's own base-64 (``MemoryBlock::toBase64Encoding``): N is the number of bytes, then one
character per 6 bits, least significant bit first, from the alphabet below. It is not standard base-64.
"""
import re
import struct

ALPHABET = '.ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+'
_INDEX = {c: i for i, c in enumerate(ALPHABET)}


def juce_decode(text):
    """'N.chars' -> bytes"""
    n, chars = text.split('.', 1)
    n = int(n)
    out = bytearray(n)
    pos = 0
    for c in chars:
        v = _INDEX[c]
        for bit in range(6):
            if v & (1 << bit):
                byte = pos >> 3
                if byte < n:
                    out[byte] |= 1 << (pos & 7)
            pos += 1
    return bytes(out)


def juce_encode(data):
    """bytes -> 'N.chars'"""
    n = len(data)
    chars = []
    for i in range((n * 8 + 5) // 6):
        v = 0
        for bit in range(6):
            pos = i * 6 + bit
            byte = pos >> 3
            if byte < n and data[byte] & (1 << (pos & 7)):
                v |= 1 << bit
        chars.append(ALPHABET[v])
    return '%d.%s' % (n, ''.join(chars))


def split_state(raw):
    """state file bytes -> (xml text, trailing bytes)"""
    if raw[:4] != b'VC2!':
        raise ValueError('not a JUCE VST3 state file (no VC2! header)')
    size = struct.unpack('<I', raw[4:8])[0]
    return raw[8:8 + size].decode('utf-8'), raw[8 + size:]


def join_state(xml, tail=b'\x00'):
    body = xml.encode('utf-8')
    return b'VC2!' + struct.pack('<I', len(body)) + body + tail


def get_component(raw):
    """the bytes the plugin itself saved (the decoded <IComponent>)"""
    xml, _ = split_state(raw)
    m = re.search(r'<IComponent>([^<]*)</IComponent>', xml)
    if not m:
        raise ValueError('no <IComponent> in the state')
    return juce_decode(m.group(1))


def set_component(raw, data):
    """a new state file: `raw` with the plugin's own bytes replaced by `data`.
    <IEditController>, when present, gets the same bytes."""
    xml, tail = split_state(raw)
    enc = juce_encode(data)
    xml = re.sub(r'<IComponent>[^<]*</IComponent>', '<IComponent>' + enc + '</IComponent>', xml)
    xml = re.sub(r'<IEditController>[^<]*</IEditController>', '<IEditController>' + enc + '</IEditController>', xml)
    return join_state(xml, tail)


if __name__ == '__main__':
    import sys
    raw = open(sys.argv[1], 'rb').read()
    inner = get_component(raw)
    print('round trip (decode, encode) gives the same file:', set_component(raw, inner) == raw)
    print('plugin bytes:', len(inner))
    print(''.join(chr(c) if 32 <= c < 127 else '.' for c in inner[:400]))
