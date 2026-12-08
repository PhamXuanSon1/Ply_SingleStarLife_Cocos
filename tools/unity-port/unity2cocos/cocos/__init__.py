"""Phía Cocos của bộ tool (chỉ stdlib).

- ids: uuid ổn định, nén/giải nén uuid như Cocos 3.8, sub-asset id, fileId.
- jsonio: đọc/ghi JSON Cocos giữ nguyên định dạng (số kiểu JavaScript, LF/CRLF).
- quat: Quat.fromEuler / toEuler của engine.
- cc_scene: sửa .scene/.prefab (tìm node, thêm node/component, gỡ cây con, compact).
- cocos_assets: meta Creator 3.8.8 (gộp, không ghi đè chỉnh sửa trong editor), dựng scene/prefab mới.
- scene_set: lệnh `scene-set`.
- gltf: ghi .glb (mesh nhiều submesh, skin).
"""
