"""Phía Unity của bộ tool (chỉ stdlib).

- cli: UserError, Tally, setup_stdio, run (quy ước exit code của mọi lệnh).
- unity_yaml: đọc YAML text của Unity (.unity .prefab .asset .mat .anim .meta), helper giá trị/material/UnityEvent.
- guid_index: tìm gốc nguồn (project Unity, export AssetRipper, thư mục asset), guid -> đường dẫn, tên script/shader.
- unity_tree: cây GameObject của scene/prefab, mở PrefabInstance, không văng vì stripped.
- rotmath: Euler/quaternion Unity (ZXY) và Cocos (YZX), ghép TRS world.
- axes: đổi trục Unity -> Cocos theo quy ước lật X (docs/06 §5.4).
- color: màu và ánh sáng theo docs/06 §5.
- builtin_shaders: bảng shader/material/mesh built-in, đọc file .shader, property màu/texture chính.
"""
