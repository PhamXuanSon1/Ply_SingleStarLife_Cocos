"""Lệnh `apk-audio`: xuất AudioClip từ APK / bundle ra wav (mặc định), mp3 hoặc ogg.

    u2c.py apk-audio <apk|xapk|thư mục|bundle> <thư mục ra> [--name LỌC...] [--format wav|mp3|ogg]
                     [--bitrate 128k] [--ffmpeg <đường dẫn ffmpeg>]

- Đọc dữ liệu clip bằng AudioClip.samples của UnityPy: tự đọc .resource / .resS kể cả khi nằm trong bundle
  (Addressables, 'archive:/CAB-...'), giải FSB5 bằng FMOD đi kèm UnityPy (fmod_toolkit, chạy trên Windows/macOS/Linux).
  Không còn mở file theo basename(m_Source) như apk_bgm cũ, cũng không cần DLL riêng của Windows.
- wav: không cần gì thêm. Clip gốc là Ogg/M4A (không bọc FSB) thì cần ffmpeg để ra wav; không có ffmpeg thì giữ
  định dạng gốc và cảnh báo.
- mp3 / ogg: cần ffmpeg (--ffmpeg, rồi PATH, rồi ffmpeg-static của extension playable-size-inspector trong repo).
  Không tìm thấy -> báo lỗi trước khi nạp APK.
- docs/06 §7: đưa vào Cocos bằng mp3 (ffmpeg -b:a 128k) đặt trong assets/4.Sounds/Use/.
"""
import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
import tempfile

from ..core import cli
from ..core.cli import UserError
from . import loader
from .export import UniqueNames
from .objects import Objects, key

FORMATS = ('wav', 'mp3', 'ogg')
CODECS = {'mp3': ['-codec:a', 'libmp3lame'], 'ogg': ['-codec:a', 'libvorbis'], 'wav': ['-codec:a', 'pcm_s16le']}
# ffmpeg đi kèm extension playable-size-inspector của repo base (sau npm install), tính từ thư mục tool
TOOL_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO_FFMPEG = os.path.join(os.path.dirname(os.path.dirname(TOOL_ROOT)), 'extensions', 'playable-size-inspector',
                           'node_modules', 'ffmpeg-static')


def find_ffmpeg(explicit=None):
    """Đường dẫn ffmpeg: --ffmpeg (phải tồn tại), rồi PATH, rồi ffmpeg-static trong repo. Không có -> None."""
    if explicit:
        if not os.path.isfile(explicit):
            raise UserError(f'không tìm thấy ffmpeg: {explicit}')
        return os.path.abspath(explicit)
    found = shutil.which('ffmpeg')
    if found:
        return found
    for exe in ('ffmpeg.exe', 'ffmpeg'):
        cand = os.path.join(REPO_FFMPEG, exe)
        if os.path.isfile(cand):
            return cand
    return None


def match_name(name, filters):
    """Lọc tên clip: không có filter -> mọi clip; filter có * ? [ -> glob; không thì chứa chuỗi (không phân biệt hoa)."""
    if not filters:
        return True
    low = (name or '').lower()
    for f in filters:
        fl = f.lower()
        if any(ch in fl for ch in '*?['):
            if fnmatch.fnmatchcase(low, fl):
                return True
        elif fl in low:
            return True
    return False


def sample_format(data):
    """Định dạng của bytes do AudioClip.samples trả: 'wav' | 'ogg' | 'm4a' | None."""
    head = bytes(data[:12])
    if head[:4] == b'RIFF':
        return 'wav'
    if head[:4] == b'OggS':
        return 'ogg'
    if head[4:8] == b'ftyp':
        return 'm4a'
    return None


def convert(ffmpeg, src, dst, fmt, bitrate):
    """Chạy ffmpeg src -> dst. Lỗi -> RuntimeError kèm vài dòng cuối của stderr."""
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', src] + CODECS[fmt]
    if fmt != 'wav':
        cmd += ['-b:a', bitrate]
    cmd.append(dst)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) == 0:
        tail = ' | '.join((r.stderr or '').strip().splitlines()[-3:])
        raise RuntimeError(f'ffmpeg exit {r.returncode}: {tail}')


def main(argv):
    parser = argparse.ArgumentParser(
        prog='u2c.py apk-audio',
        description='Xuất AudioClip từ APK / XAPK / thư mục / bundle Unity ra wav (mặc định), mp3 hoặc ogg.',
        epilog='Ví dụ: u2c.py apk-audio game.apk sounds --name bgm "sfx_*" --format mp3 --bitrate 128k')
    parser.add_argument('input', help=loader.INPUT_HELP)
    parser.add_argument('out', help='thư mục ra (tạo nếu chưa có; file cùng tên bị ghi đè)')
    parser.add_argument('--name', nargs='+', action='extend', default=[], metavar='LỌC',
                        help='chỉ xuất clip có tên chứa chuỗi này (không phân biệt hoa thường) hoặc khớp glob (*, ?)')
    parser.add_argument('--format', choices=FORMATS, default='wav', help='định dạng ra (mặc định wav)')
    parser.add_argument('--bitrate', default='128k', help='bitrate cho mp3/ogg (mặc định 128k, docs/06 §7)')
    parser.add_argument('--ffmpeg', help='đường dẫn ffmpeg (mặc định: PATH, rồi ffmpeg-static của extension '
                                         'playable-size-inspector trong repo)')
    args = parser.parse_args(argv)
    cli.existing_path(args.input)
    ffmpeg = find_ffmpeg(args.ffmpeg)
    if args.format != 'wav' and not ffmpeg:
        raise UserError(f'--format {args.format} cần ffmpeg nhưng không tìm thấy trong PATH. Truyền --ffmpeg '
                        f'<đường dẫn>, hoặc chạy "npm install" trong extensions/playable-size-inspector '
                        f'(có ffmpeg-static), hoặc dùng --format wav.')
    # thiếu FMOD (đi kèm UnityPy để giải FSB5) -> cli.run báo exit 3 ngay, trước khi nạp APK
    import fmod_toolkit  # noqa: F401
    out_dir = os.path.abspath(args.out)
    if os.path.isfile(out_dir):
        raise UserError(f'thư mục ra là một file: {args.out}')
    tally = cli.Tally()
    failures = cli.Tally()
    written = 0
    with loader.open_input(args.input, tally) as src:
        objs = Objects(src.objects, tally)
        clips = [o for o in objs.of_type('AudioClip') if match_name(objs.name(o), args.name)]
        total = len(objs.of_type('AudioClip'))
        print(f'Nguồn: {src.describe()}')
        if not clips:
            raise UserError(f'không có AudioClip nào khớp {args.name} (có {total} clip; xem apk-inventory --type audio)'
                            if args.name else 'không có AudioClip nào trong đầu vào')
        os.makedirs(out_dir, exist_ok=True)
        names = UniqueNames()
        tmp = tempfile.mkdtemp(prefix='u2c-audio-')
        try:
            for o in sorted(clips, key=lambda c: (objs.name(c).lower(), key(c))):
                nm = objs.name(o)
                try:
                    samples = o.read().samples
                except ModuleNotFoundError:
                    raise
                except Exception as err:
                    failures.add('AudioClip không giải được', f'{nm} [{key(o)}]: {type(err).__name__}: {err}')
                    continue
                if not samples:
                    failures.add('AudioClip không có dữ liệu', f'{nm} [{key(o)}]')
                    continue
                for sname, data in samples.items():
                    base = os.path.splitext(sname)[0] if len(samples) > 1 else nm
                    have = sample_format(data) or 'bin'
                    want = args.format
                    if have == want:
                        fname = names.get(base, '.' + want)
                        with open(os.path.join(out_dir, fname), 'wb') as fh:
                            fh.write(bytes(data))
                    elif ffmpeg:
                        tmp_in = os.path.join(tmp, f'in_{written}.{have}')
                        with open(tmp_in, 'wb') as fh:
                            fh.write(bytes(data))
                        fname = names.get(base, '.' + want)
                        try:
                            convert(ffmpeg, tmp_in, os.path.join(out_dir, fname), want, args.bitrate)
                        except (RuntimeError, OSError) as err:
                            failures.add('ffmpeg không đổi được', f'{nm}: {err}')
                            continue
                    else:
                        fname = names.get(base, '.' + have)
                        with open(os.path.join(out_dir, fname), 'wb') as fh:
                            fh.write(bytes(data))
                        tally.add(f'giữ định dạng gốc {have} (cần ffmpeg để ra {want})', fname)
                    written += 1
                    print(f'  {fname}')
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f'-> {written} file trong {args.out} ({len(clips)}/{total} clip)')
    tally.report()
    failures.report(title='Lỗi (clip không xuất được)')
    if written == 0:
        print('Lỗi: không xuất được clip nào.', file=sys.stderr)
        return 1
    return 1 if failures else 0
