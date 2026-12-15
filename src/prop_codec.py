# -*- coding: utf-8 -*-
"""Unified IL-2 .properties codec and line-preserving patcher."""
import re

_U_RE = re.compile(r'\\u([0-9A-Fa-f]{4})')
_KV_RE = re.compile(r'^(\S+)([ \t]+)(.*)$')
_NUM_RE = re.compile(r'^(\d+)([ \t]+)(.*)$')


def decode_prop_value(raw_val: str) -> str:
    """Decode \\uXXXX escapes, literal \\n and \\t into Python unicode string."""
    s = _U_RE.sub(lambda m: chr(int(m.group(1), 16)), raw_val)
    s = s.replace('\\n', '\n').replace('\\t', '\t')
    return s


def encode_prop_value(s: str) -> str:
    """Encode a Unicode string to pure ASCII .properties value safely.

    - Normalizes CRLF/CR to literal \\n (never emits real newlines).
    - Escapes real tabs to literal \\t.
    - Rejects non-BMP characters (> 0xFFFF) incompatible with \\uXXXX.
    """
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    out = []
    for ch in s:
        code = ord(ch)
        if code > 0xFFFF:
            raise ValueError(f'Non-BMP character U+{code:X} ({ch!r}) cannot be encoded as \\uXXXX')
        if ch == '\n':
            out.append('\\n')
        elif ch == '\t':
            out.append('\\t')
        elif code < 128:
            out.append(ch)
        else:
            out.append(f'\\u{code:04X}')
    res = ''.join(out)
    res.encode('ascii')
    return res


def detect_eol(raw_bytes: bytes) -> str:
    """Detect whether raw bytes use CRLF or LF line endings."""
    return '\r\n' if b'\r\n' in raw_bytes else '\n'


def patch_properties_bytes(
    raw_bytes: bytes,
    kv_map: dict,
    min_pad: int = 24,
    preserve_ampersand: bool = False,
    append_if_missing: dict | None = None,
    numeric_keys: bool = False,
) -> tuple[bytes, int]:
    """Patch a .properties byte stream in-place by key while preserving untranslated lines & EOL."""
    eol = detect_eol(raw_bytes)
    text = raw_bytes.decode('latin-1')
    lines = text.split(eol)
    pat = _NUM_RE if numeric_keys else _KV_RE
    out_lines = []
    seen_keys = set()
    hits = 0

    for line in lines:
        stripped = line.lstrip()
        if not stripped or stripped.startswith('#') or stripped.startswith('//'):
            out_lines.append(line)
            continue
        m = pat.match(line)
        if m:
            key, sep, orig_val = m.group(1), m.group(2), m.group(3)
            seen_keys.add(key)
            if key in kv_map:
                zh = kv_map[key]
                if preserve_ampersand and orig_val.startswith('&') and '&' not in zh:
                    zh = '&' + zh
                enc = encode_prop_value(zh)
                # Single-space separator for Missions properties (min_pad=1), padded columns for SFS tables
                if min_pad <= 1:
                    out_lines.append(f'{key} {enc}')
                else:
                    out_lines.append(key.ljust(max(min_pad, len(key) + 1)) + enc)
                hits += 1
                continue
        out_lines.append(line)

    if append_if_missing:
        for key, zh in append_if_missing.items():
            if key not in seen_keys:
                enc = encode_prop_value(zh)
                if min_pad <= 1:
                    out_lines.append(f'{key} {enc}')
                else:
                    out_lines.append(key.ljust(max(min_pad, len(key) + 1)) + enc)
                hits += 1

    return eol.join(out_lines).encode('ascii'), hits


_MSG_CUE_RE = re.compile(r'^(\d+:\d+)([ \t]+)(\S.*)$')


def patch_training_msg_bytes(raw_bytes: bytes, ts_map: dict) -> tuple[bytes, int]:
    """Patch Training/*.msg cues by timestamp while preserving blank clear-screen cues and EOL."""
    eol = detect_eol(raw_bytes)
    text = raw_bytes.decode('latin-1')
    lines = text.split(eol)
    out_lines = []
    hits = 0

    for line in lines:
        m = _MSG_CUE_RE.match(line)
        if m:
            ts, sep = m.group(1), m.group(2)
            if ts in ts_map:
                enc = encode_prop_value(ts_map[ts])
                out_lines.append(f'{ts}{sep}{enc}')
                hits += 1
                continue
        out_lines.append(line)

    return eol.join(out_lines).encode('ascii'), hits


def patch_dgen_campaign_dat_bytes(raw_bytes: bytes, entry: dict) -> tuple[bytes, int]:
    """Patch DGen/campaigns*.dat (title line, description line, theater ID rows) with \\uXXXX ASCII."""
    eol = detect_eol(raw_bytes)
    lines = raw_bytes.decode('latin-1').split(eol)
    if len(lines) < 3:
        raise ValueError(f'Unexpected DGen campaign dat line count: {len(lines)}')

    out_lines = [
        encode_prop_value(entry['title']),
        encode_prop_value(entry['description']),
    ]
    hits = 2
    theaters = entry.get('theaters', {})
    for line in lines[2:]:
        m = _KV_RE.match(line)
        if m:
            cid = m.group(1)
            if cid in theaters:
                out_lines.append(f"{cid} {encode_prop_value(theaters[cid])}")
                hits += 1
                continue
        out_lines.append(line)

    return eol.join(out_lines).encode('ascii'), hits
