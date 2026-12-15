# -*- coding: utf-8 -*-
"""Instantiate static Noto Sans SC Regular/Bold TTFs and subset to required patch codepoints."""
import io
import json
import os
import sys
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENG_DIR = os.path.dirname(SCRIPT_DIR)
FONTS_DIR = os.path.join(ENG_DIR, 'fonts')
SRC_VF = r'C:\Windows\Fonts\NotoSansSC-VF.ttf'

OFL_TEXT = """SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007

Font Package Attribution:
- Font Family: Noto Sans SC (Subsetted Static Regular & Bold from NotoSansSC-VF.ttf)
- Copyright: Google LLC / SIL Open Font License 1.1

--------------------------------------------------------------------------------
PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded,
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the Copyright
Holder. This restriction applies only to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the fonts or their derivatives.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def collect_required_codepoints() -> tuple[set[int], set[int]]:
    data_chars = set()
    for sub in ('sfs', 'loose'):
        d = os.path.join(ENG_DIR, 'data', sub)
        for fn in sorted(os.listdir(d)):
            if not fn.endswith('.json'):
                continue
            obj = json.load(open(os.path.join(d, fn), encoding='utf-8'))
            stack = [obj]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    stack.extend(cur.values())
                elif isinstance(cur, str):
                    for ch in cur:
                        o = ord(ch)
                        if o >= 0x20:
                            data_chars.add(o)

    base = (
        set(range(0x20, 0x7F))
        | set(range(0xA0, 0x180))
        | set(range(0x2010, 0x2028))
        | set(range(0x2018, 0x2020))
        | set(range(0x3000, 0x3020))
        | set(range(0xFF01, 0xFF60))
    )
    return data_chars, (data_chars | base)


def build_static_subset(wght: float, unicodes: set[int], out_path: str, must_have: set[int]) -> None:
    vf = TTFont(SRC_VF)
    static_font = instantiateVariableFont(vf, {'wght': wght}, inplace=False)
    vf.close()

    opts = Options()
    opts.hinting = True
    opts.legacy_kern = True
    opts.notdef_glyph = True
    opts.notdef_outline = True
    opts.name_IDs = ['*']
    opts.name_legacy = True
    opts.name_languages = ['*']
    opts.layout_features = []
    opts.drop_tables += ['GSUB', 'GPOS', 'GDEF', 'BASE', 'STAT', 'vhea', 'vmtx']
    subsetter = Subsetter(options=opts)
    subsetter.populate(unicodes=sorted(unicodes))
    subsetter.subset(static_font)

    if 'OS/2' in static_font:
        static_font['OS/2'].fsSelection = 0x20 if wght >= 600 else 0x40

    buf = io.BytesIO()
    static_font.save(buf)
    static_font.close()
    raw_ttf = buf.getvalue()
    with open(out_path, 'wb') as f:
        f.write(raw_ttf)

    # Strict verification on reloaded TTF
    chk = TTFont(out_path)
    assert chk.sfntVersion == '\x00\x01\x00\x00', f'Unexpected sfntVersion: {chk.sfntVersion!r}'
    assert 'glyf' in chk, 'Missing glyf table'
    for bad_tbl in ('fvar', 'gvar', 'CFF ', 'CFF2', 'STAT', 'BASE', 'GSUB', 'GPOS', 'GDEF', 'vhea', 'vmtx'):
        assert bad_tbl not in chk, f'Forbidden table present: {bad_tbl}'
    assert chk['head'].yMin >= -400, f"head.yMin out of bounds: {chk['head'].yMin}"
    assert chk['head'].yMax <= 1100, f"head.yMax out of bounds: {chk['head'].yMax}"
    assert chk['head'].xMax <= 1100, f"head.xMax out of bounds: {chk['head'].xMax}"
    assert chk['hhea'].advanceWidthMax <= 1100, f"hhea.advanceWidthMax out of bounds: {chk['hhea'].advanceWidthMax}"
    cmap = chk.getBestCmap() or {}
    missing = sorted(c for c in must_have if c not in cmap)
    chk.close()
    if missing:
        raise RuntimeError(f'{out_path} missing {len(missing)} required codepoints: {[hex(c) for c in missing[:10]]}')
    print(f'Built & verified {os.path.basename(out_path)}: {len(raw_ttf):,} B, cmap={len(cmap)} glyphs')


def main() -> None:
    if not os.path.exists(SRC_VF):
        raise FileNotFoundError(f'Source variable font not found: {SRC_VF}')
    os.makedirs(FONTS_DIR, exist_ok=True)
    data_chars, all_unicodes = collect_required_codepoints()
    must_have = data_chars | set(range(0x20, 0x7F))
    print(f'Required data codepoints={len(data_chars)}, full subset target={len(all_unicodes)}')

    build_static_subset(400.0, all_unicodes, os.path.join(FONTS_DIR, 'NotoSansSC-Regular-subset.ttf'), must_have)
    build_static_subset(700.0, all_unicodes, os.path.join(FONTS_DIR, 'NotoSansSC-Bold-subset.ttf'), must_have)
    with open(os.path.join(FONTS_DIR, 'OFL-1.1.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(OFL_TEXT)
    print('Wrote OFL-1.1.txt')


if __name__ == '__main__':
    main()
