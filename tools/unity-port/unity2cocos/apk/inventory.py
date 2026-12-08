"""Lệnh `apk-inventory`: liệt kê nội dung Unity của APK / XAPK / thư mục / bundle.

    u2c.py apk-inventory <apk|xapk|thư mục|bundle> [--type mesh material ...] [--limit N] [--json [FILE]]

In phiên bản Unity, số object theo loại, rồi từng mục: scene (kèm GameObject gốc), mesh, material (kèm tên shader),
shader, texture, sprite, audio, animation clip, animator controller, script của MonoBehaviour.
- Nạp cả data.unity3d, bundle Addressables (assets/aa), file split, OBB và .apk lồng (xem apk/loader.py).
- Tên shader đọc từ m_ParsedForm.m_Name (bản build để m_Name rỗng). Số material của shader đếm theo object shader
  (bản trùng tên, vd một bản trong bundle và một trong resources, đếm riêng như glsl --list).
- --json không FILE: stdout chỉ có JSON (thông báo của UnityPy chuyển sang stderr).
- Không có object nào -> exit 2. Mục đọc lỗi được đếm và in cuối lệnh.
"""
import argparse
import collections
import contextlib
import json
import os
import sys

from ..core import cli
from ..core.cli import UserError
from . import loader
from .objects import PLATFORM_NAMES, Objects, key, roots_by_file, scene_files, texture_format

SECTIONS = ('scene', 'mesh', 'material', 'shader', 'texture', 'sprite', 'audio', 'anim', 'animator', 'script')
COUNT_TYPES = ('GameObject', 'Mesh', 'SkinnedMeshRenderer', 'Material', 'Shader', 'Texture2D', 'Sprite', 'AudioClip',
               'AnimationClip', 'AnimatorController', 'MonoBehaviour', 'ParticleSystem', 'Light', 'Camera')
AUDIO_FORMATS = {0: 'PCM', 1: 'Vorbis', 2: 'ADPCM', 3: 'MP3', 4: 'VAG', 5: 'HEVAG', 6: 'XMA', 7: 'AAC', 8: 'GCADPCM',
                 9: 'ATRAC9'}


def _vertex_count(d):
    vd = d.get('m_VertexData') or {}
    n = vd.get('m_VertexCount')
    if n is None:
        cm = d.get('m_CompressedMesh') or {}
        n = ((cm.get('m_Vertices') or {}).get('m_NumItems') or 0) // 3
    return int(n or 0)


def collect_inventory(objs, sections):
    """Dict inventory (thuần dữ liệu, dùng cho text và JSON)."""
    inv = {}
    if 'scene' in sections:
        scenes = scene_files(objs)
        roots = roots_by_file(objs, set(scenes))
        go_count = collections.Counter(id(o.assets_file) for o in objs.of_type('GameObject'))
        rows = []
        for f, label in scenes.items():
            rows.append({'file': (f.name or '').replace('\\', '/').split('/')[-1], 'scene': label,
                         'game_objects': go_count.get(id(f), 0),
                         'roots': [objs.name(go) for _, go in roots.get(f, [])]})
        rows.sort(key=lambda r: (r['file'].startswith('CAB-'), _level_index(r['file']), r['scene']))
        inv['scene'] = rows
    if 'mesh' in sections:
        rows = []
        for o in objs.of_type('Mesh'):
            d = objs.tree(o, 'Mesh')
            if d is None:
                continue
            rows.append({'name': d.get('m_Name') or '', 'key': key(o), 'vertices': _vertex_count(d),
                         'submeshes': len(d.get('m_SubMeshes') or []),
                         'skinned': bool(d.get('m_BindPose') or d.get('m_BoneNameHashes')),
                         'blend_shapes': len(((d.get('m_Shapes') or {}).get('shapes')) or [])})
        inv['mesh'] = sorted(rows, key=lambda r: (r['name'].lower(), r['key']))
    if 'material' in sections:
        rows = []
        for o in objs.of_type('Material'):
            d = objs.tree(o, 'Material')
            if d is None:
                continue
            sobj = objs.deref(o, d.get('m_Shader'), 'shader của material')
            sname = objs.shader(sobj)[0] if sobj is not None else ''
            kw = d.get('m_ValidKeywords')
            if kw is None:
                kw = (d.get('m_ShaderKeywords') or '').split()
            rows.append({'name': d.get('m_Name') or '', 'key': key(o), 'shader': sname,
                         'shader_key': key(sobj) if sobj is not None else None, 'keywords': list(kw)})
        inv['material'] = sorted(rows, key=lambda r: (r['name'].lower(), r['key']))
    if 'shader' in sections:
        # theo object shader (không theo tên): hai bản trùng tên mỗi bản một số riêng
        used = collections.Counter(m['shader_key'] for m in inv.get('material', []) if m['shader_key'])
        rows = []
        for o in objs.of_type('Shader'):
            name, props, _ = objs.shader(o)
            d = objs.tree(o, 'Shader') or {}
            pf = d.get('m_ParsedForm') or {}
            passes = sum(len(ss.get('m_Passes') or []) for ss in pf.get('m_SubShaders') or [])
            rows.append({'name': name, 'key': key(o),
                         'platforms': [PLATFORM_NAMES.get(p, str(p)) for p in d.get('platforms') or []],
                         'passes': passes, 'properties': len(props or []),
                         'materials': used.get(key(o), 0) if 'material' in inv else None})
        inv['shader'] = sorted(rows, key=lambda r: (r['name'].lower(), r['key']))
    if 'texture' in sections:
        rows = []
        for o in objs.of_type('Texture2D'):
            d = objs.tree(o, 'Texture2D')
            if d is None:
                continue
            rows.append({'name': d.get('m_Name') or '', 'key': key(o), 'width': d.get('m_Width', 0),
                         'height': d.get('m_Height', 0), 'format': texture_format(d.get('m_TextureFormat'))})
        inv['texture'] = sorted(rows, key=lambda r: (-(r['width'] or 0) * (r['height'] or 0), r['name'].lower()))
    if 'sprite' in sections:
        inv['sprite'] = sorted(({'name': objs.name(o), 'key': key(o)} for o in objs.of_type('Sprite')),
                               key=lambda r: (r['name'].lower(), r['key']))
    if 'audio' in sections:
        rows = []
        for o in objs.of_type('AudioClip'):
            d = objs.tree(o, 'AudioClip')
            if d is None:
                continue
            rows.append({'name': d.get('m_Name') or '', 'key': key(o), 'length': round(float(d.get('m_Length') or 0), 3),
                         'channels': d.get('m_Channels'), 'frequency': d.get('m_Frequency'),
                         'format': AUDIO_FORMATS.get(d.get('m_CompressionFormat'), str(d.get('m_CompressionFormat')))})
        inv['audio'] = sorted(rows, key=lambda r: (r['name'].lower(), r['key']))
    if 'anim' in sections:
        rows = []
        for o in objs.of_type('AnimationClip'):
            d = objs.tree(o, 'AnimationClip')
            if d is None:
                continue
            rows.append({'name': d.get('m_Name') or '', 'key': key(o), 'legacy': bool(d.get('m_Legacy')),
                         'events': len(d.get('m_Events') or [])})
        inv['anim'] = sorted(rows, key=lambda r: (r['name'].lower(), r['key']))
    if 'animator' in sections:
        inv['animator'] = sorted(({'name': objs.name(o), 'key': key(o), 'type': o.type.name}
                                  for o in objs.of_type('AnimatorController', 'AnimatorOverrideController')),
                                 key=lambda r: (r['name'].lower(), r['key']))
    if 'script' in sections:
        c = collections.Counter(objs.script_name(o) for o in objs.of_type('MonoBehaviour'))
        inv['script'] = [{'class': k, 'count': n} for k, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))]
    return inv


def _level_index(name):
    return int(name[5:]) if name.startswith('level') and name[5:].isdigit() else 10 ** 6


def _limited(rows, limit):
    return rows if not limit else rows[:limit]


def print_inventory(src, counts, inv, limit, out=None):
    out = out or sys.stdout
    p = lambda *a: print(*a, file=out)  # noqa: E731
    p(f'Nguồn: {src.describe()}')
    vers = src.versions()
    p(f'Unity: {src.unity_version() or "?"}' + (f' (khác: {", ".join(v for v in vers if v != src.unity_version())})'
                                                if len(vers) > 1 else ''))
    p(f'Object: {sum(counts.values())} (' + ', '.join(f'{t} {counts[t]}' for t in COUNT_TYPES if counts.get(t)) + ')')

    def head(title, rows, limited=True):
        more = f', in {limit} đầu' if limited and limit and len(rows) > limit else ''
        p(f'\n== {title} ({len(rows)}{more})')

    if 'scene' in inv:
        head('Scene', inv['scene'], limited=False)
        for r in inv['scene']:
            roots = r['roots']
            shown = ', '.join(roots[:12]) + (f', ... (+{len(roots) - 12})' if len(roots) > 12 else '')
            p(f'  {r["file"]}  {r["scene"]}  [GameObject {r["game_objects"]}, gốc {len(roots)}]: {shown}')
    if 'mesh' in inv:
        head('Mesh', inv['mesh'])
        for r in _limited(inv['mesh'], limit):
            extra = (' skinned' if r['skinned'] else '') + (f' blendshape {r["blend_shapes"]}' if r['blend_shapes'] else '')
            p(f'  {r["name"]}  đỉnh {r["vertices"]}  submesh {r["submeshes"]}{extra}  [{r["key"]}]')
    if 'material' in inv:
        head('Material', inv['material'])
        for r in _limited(inv['material'], limit):
            kw = f'  keyword: {" ".join(r["keywords"])}' if r['keywords'] else ''
            p(f'  {r["name"]}  shader "{r["shader"]}"{kw}')
    if 'shader' in inv:
        head('Shader', inv['shader'])
        for r in _limited(inv['shader'], limit):
            used = f'  material {r["materials"]}' if r['materials'] is not None else ''
            p(f'  "{r["name"]}"  {"/".join(r["platforms"]) or "-"}  pass {r["passes"]}{used}')
    if 'texture' in inv:
        head('Texture2D (lớn trước)', inv['texture'])
        for r in _limited(inv['texture'], limit):
            p(f'  {r["name"]}  {r["width"]}x{r["height"]}  {r["format"]}')
    if 'sprite' in inv:
        head('Sprite', inv['sprite'])
        for r in _limited(inv['sprite'], limit):
            p(f'  {r["name"]}')
    if 'audio' in inv:
        head('AudioClip', inv['audio'])
        for r in _limited(inv['audio'], limit):
            p(f'  {r["name"]}  {r["length"]}s  {r["channels"]}ch {r["frequency"]}Hz  {r["format"]}')
    if 'anim' in inv:
        head('AnimationClip', inv['anim'])
        for r in _limited(inv['anim'], limit):
            p(f'  {r["name"]}' + (' (legacy)' if r['legacy'] else '') + (f'  event {r["events"]}' if r['events'] else ''))
    if 'animator' in inv:
        head('AnimatorController', inv['animator'])
        for r in _limited(inv['animator'], limit):
            p(f'  {r["name"]}' + ('' if r['type'] == 'AnimatorController' else f' ({r["type"]})'))
    if 'script' in inv:
        head('Script (MonoBehaviour theo class)', inv['script'])
        for r in _limited(inv['script'], limit):
            p(f'  {r["class"]}  x{r["count"]}')


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py apk-inventory',
        description='Liệt kê scene (kèm GameObject gốc), mesh, material (kèm shader), shader, texture, sprite, audio, '
                    'animation, animator, script trong APK / XAPK / APKS / AAB / OBB / thư mục / bundle Unity.',
        epilog='Ví dụ: u2c.py apk-inventory game.apk --type scene material shader | '
               'u2c.py apk-inventory game.xapk --json inventory.json')
    parser.add_argument('input', help=loader.INPUT_HELP)
    parser.add_argument('--type', nargs='+', choices=SECTIONS, metavar='LOẠI',
                        help='chỉ in các mục này: ' + ', '.join(SECTIONS) + ' (mặc định: tất cả)')
    parser.add_argument('--limit', type=int, default=40, help='số dòng tối đa mỗi mục khi in text (0 = tất cả; '
                                                              'mặc định 40). JSON luôn đủ.')
    parser.add_argument('--json', nargs='?', const='-', metavar='FILE',
                        help='xuất JSON (không có FILE: in ra stdout thay cho text)')
    args = parser.parse_args(argv)
    if args.limit < 0:
        raise UserError('--limit phải >= 0')
    sections = tuple(args.type or SECTIONS)
    if args.json and args.json != '-':
        target = os.path.abspath(args.json)
        if os.path.isdir(target):
            raise UserError(f'--json: là một thư mục, cần đường dẫn file: {args.json}')
        if not os.path.isdir(os.path.dirname(target)):
            raise UserError(f'--json: thư mục chứa file chưa có: {os.path.dirname(target)}')
    cli.existing_path(args.input)
    tally = cli.Tally()
    stdout = sys.stdout
    # --json ra stdout: mọi thứ khác in trong lúc đọc (UnityPy print) sang stderr để stdout là JSON hợp lệ
    quiet = contextlib.redirect_stdout(sys.stderr) if args.json == '-' else contextlib.nullcontext()
    with quiet, loader.open_input(args.input, tally) as src:
        objs = Objects(src.objects, tally)
        counts = objs.counts()
        inv = collect_inventory(objs, sections)
        if args.json:
            doc = {'source': src.describe(), 'unity_version': src.unity_version(),
                   'versions': dict(src.versions()), 'counts': dict(sorted(counts.items())), **inv}
            text = json.dumps(doc, ensure_ascii=False, indent=1)
            if args.json == '-':
                print(text, file=stdout)
            else:
                with open(args.json, 'w', encoding='utf-8', newline='\n') as fh:
                    fh.write(text + '\n')
                print_inventory(src, counts, inv, args.limit)
                print(f'\nĐã ghi JSON: {args.json}')
        else:
            print_inventory(src, counts, inv, args.limit)
    tally.report()
    return 0
