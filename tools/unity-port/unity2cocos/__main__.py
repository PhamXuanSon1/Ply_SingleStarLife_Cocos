"""CLI: python -B -P tools/unity-port/u2c.py <lệnh> [tham số]  (hoặc python -m unity2cocos với cwd = tools/unity-port).

Mỗi lệnh là một module có `main(argv) -> int`, chỉ import khi được gọi: thiếu gói của lệnh này
(UnityPy, Pillow...) không làm hỏng lệnh khác.
"""
import importlib
import sys

from .core import cli

# nhóm -> [(lệnh, module, mô tả)]
GROUPS = [
    ('Soi nguồn Unity (project, export AssetRipper)', [
        ('project-scan', 'unity2cocos.inspect.project_scan',
         'Quét một lần: Unity version, color space, pipeline + quality, RenderSettings, scene, Luna'),
        ('world', 'unity2cocos.inspect.world',
         'Transform world của một GameObject, kèm giá trị quy đổi sang Cocos'),
        ('components', 'unity2cocos.inspect.components',
         'Component theo object trong scene/prefab, dump field (--tree, --colors)'),
        ('mat-info', 'unity2cocos.inspect.materials',
         'Shader, keyword, màu, texture, tiling của file .mat'),
        ('particle-info', 'unity2cocos.inspect.particles',
         'Tóm tắt ParticleSystem trong scene/prefab'),
        ('strings', 'unity2cocos.inspect.strings',
         'Tìm chuỗi ASCII/UTF-16 trong file nhị phân'),
    ]),
    ('APK / bundle (UnityPy)', [
        ('apk-inventory', 'unity2cocos.apk.inventory',
         'Liệt kê scene, GameObject, mesh, material, shader, audio trong APK/XAPK/thư mục'),
        ('apk-export', 'unity2cocos.apk.export',
         'Xuất cây GameObject, mesh (glb), texture (png), màu material từ APK'),
        ('apk-audio', 'unity2cocos.apk.audio',
         'Xuất AudioClip ra wav/ogg/mp3'),
        ('glsl', 'unity2cocos.apk.glsl',
         'Lấy GLSL đúng biến thể (keyword) của một shader'),
    ]),
    ('Chuyển đổi sang Cocos', [
        ('mesh-glb', 'unity2cocos.convert.mesh_glb',
         'Mesh .asset (YAML, kể cả m_CompressedMesh) -> .glb'),
        ('rig-glb', 'unity2cocos.convert.rig',
         'SkinnedMeshRenderer + xương -> .glb có skin'),
        ('anim', 'unity2cocos.convert.anim',
         '.anim Unity -> .anim Cocos'),
        ('animgraph', 'unity2cocos.convert.animgraph',
         '.controller Unity -> .animgraph Cocos'),
        ('sprites', 'unity2cocos.convert.sprites',
         'Cắt Sprite (kể cả trong atlas) ra PNG kèm border 9-slice'),
        ('scene-set', 'unity2cocos.cocos.scene_set',
         'Sửa nhanh property/position/scale/euler/active của node trong .scene/.prefab'),
    ]),
    ('Kiểm tra phía Cocos', [
        ('validate', 'unity2cocos.check.validate',
         'Kiểm tra .scene/.prefab: __id__, uuid asset và sub-asset, __type__ script'),
        ('check-scripts', 'unity2cocos.check.check_scripts',
         'Kiểm tra script TS: mỗi file một Component, vòng import'),
        ('check-ts', 'unity2cocos.check.check_ts',
         'Type-check TypeScript của dự án bằng tsc'),
        ('cocos-scene', 'unity2cocos.check.cocos_scene',
         'In HDR, ambient, đèn, fog, camera của scene Cocos và cảnh báo theo docs/06 §5'),
    ]),
    ('Khác', [
        ('test', 'unity2cocos.tests.runner',
         'Chạy unit test của bộ tool'),
    ]),
]

COMMANDS = {name: (module, desc) for _, items in GROUPS for name, module, desc in items}


def usage():
    lines = ['Dùng: python -B -P tools/unity-port/u2c.py <lệnh> [tham số]   (<lệnh> --help để xem chi tiết)', '']
    for title, items in GROUPS:
        lines.append(f'{title}:')
        for name, _, desc in items:
            lines.append(f'  {name:<15} {desc}')
        lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    cli.setup_stdio()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(usage())
        return 0
    name, rest = argv[0], argv[1:]
    if name not in COMMANDS:
        print(f'Lỗi: không có lệnh "{name}".\n', file=sys.stderr)
        print(usage(), file=sys.stderr)
        return 2
    module_name = COMMANDS[name][0]
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as err:
        if (err.name or '').split('.')[0] in cli.PACKAGES:
            return cli.missing_dependency(err)
        if err.name and module_name.startswith(err.name):
            print(f'Lỗi: lệnh "{name}" chưa được cài đặt ({module_name}).', file=sys.stderr)
            return 2
        raise
    return cli.run(module.main, rest)


if __name__ == '__main__':
    sys.exit(main())
