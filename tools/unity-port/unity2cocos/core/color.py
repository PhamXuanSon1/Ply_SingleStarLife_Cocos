"""Phép tính màu / ánh sáng theo docs/06 §5 (Cocos Creator 3.8.8, HDR tắt, builtin-standard metallic 0).

Nguyên lý (§5, mở đầu):
- Cocos giải mã màu vật liệu/texture bằng x², xuất màu bằng sqrt (gamma 2.0, không phải 2.2).
- Màu đèn và màu ambient được đưa lên GPU nguyên giá trị (linear), nên màu Unity (dạng hiển thị) phải
  **bình phương** trước khi chép.
- Màu vật liệu (mainColor), sprite, UI, clear color, fog: **×255 chép thẳng** (§5.3, §5.5, §5.6).
- builtin-standard chia ánh sáng trực tiếp cho π, ambient thì không (§5.6).
- Giá trị LDR = lux / 38400 (§5.2: 2.6042 = 100000 lux, 2.0833 = 80000 lux).

Màu Unity là float 0–1 (m_Color, _BaseColor...). Hàm nhận tuple (r, g, b[, a]) hoặc dict {r, g, b, a}.
"""
import math

from . import cli

LUX_PER_LDR = 38400.0
KD_LINEAR = 0.96            # hệ số khuếch tán URP Lit / Standard trong project Linear (§5.6)
KD_STANDARD_GAMMA = 0.78    # Standard trong project Gamma (§5.6)
SKY_ILLUM_LDR = 1.0         # §5.6: đặt skyIllum (LDR) = 1

# Mô hình chiếu sáng của bản gốc -> cách tính điểm xuất phát (§5.6).
LIGHT_MODELS = ('linear-lit', 'standard-gamma', 'lambert-gamma', 'custom')


def _rgb(c):
    if isinstance(c, dict):
        return tuple(float(c.get(k, 0.0) or 0.0) for k in ('r', 'g', 'b'))
    return tuple(float(v) for v in tuple(c)[:3])


def rgba(c, default_alpha=1.0):
    """Màu Unity (dict {r,g,b,a} hoặc tuple) -> tuple 4 float."""
    if isinstance(c, dict):
        def f(k, d):
            try:
                return float(c.get(k, d))
            except (TypeError, ValueError):
                return d
        return (f('r', 0.0), f('g', 0.0), f('b', 0.0), f('a', default_alpha))
    t = tuple(float(v) for v in c)
    return t + (default_alpha,) * (4 - len(t)) if len(t) < 4 else t[:4]


def to255(value):
    """§5.5/§5.3: kênh màu Unity 0–1 -> 0–255 (×255, làm tròn, kẹp 0..255), không đổi gamma.

    Infinity -> 255, -Infinity / NaN -> 0 (vd _CameraFadeParams của Particles/Standard Unlit).
    """
    v = float(value)
    if math.isnan(v):
        return 0
    if math.isinf(v):
        return 255 if v > 0 else 0
    return max(0, min(255, int(round(v * 255.0))))


def color_to255(c):
    """§5.5: màu Unity (r, g, b, a) 0–1 -> tuple 0–255 chép thẳng (sprite, UI, mainColor, clear color, fog)."""
    return tuple(to255(v) for v in rgba(c))


def from255(value):
    """Ngược của to255: 0–255 -> 0–1."""
    return float(value) / 255.0


def color32(n):
    """§5.5: Color32 lưu dạng số nguyên r | g<<8 | b<<16 | a<<24 -> (r, g, b, a) 0–255."""
    n = int(n) & 0xFFFFFFFF
    return (n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF, (n >> 24) & 0xFF)


def color_space(active_color_space):
    """§5.1: ProjectSettings m_ActiveColorSpace 0 -> 'gamma', 1 -> 'linear'."""
    return 'linear' if str(active_color_space).strip() == '1' else 'gamma'


def overlay_alpha_linear(a):
    """§5.5 (project Linear): alpha Cocos cho lớp phủ đen alpha `a` ≈ 1 − (1 − a)^(1/2.2) (a = 0.5 -> 0.27).

    Là điểm bắt đầu, phải đo lại (Unity trộn trong linear, Cocos trộn trên giá trị đã mã hoá).
    """
    return 1.0 - (1.0 - float(a)) ** (1.0 / 2.2)


def lux_to_ldr(lux):
    """§5.2: giá trị LDR của Cocos = lux / 38400."""
    return float(lux) / LUX_PER_LDR


def ldr_to_lux(value):
    """§5.2: lux = LDR × 38400."""
    return float(value) * LUX_PER_LDR


def light_color(c):
    """§5.6: màu đèn — bình phương từng kênh, chuẩn hoá kênh lớn nhất về 255.

    Trả (rgb 0–255, hệ số): `hệ số` = max kênh sau bình phương, phải nhân vào illuminance.
    Ví dụ (1, 0.957, 0.839) -> ((255, 234, 180), 1.0). Đèn đen -> ((0, 0, 0), 0.0).
    """
    sq = [v * v for v in _rgb(c)]
    m = max(sq)
    if m <= 0.0:
        return (0, 0, 0), 0.0
    return tuple(to255(v / m) for v in sq), m


def illuminance_start(intensity, model):
    """§5.6: illuminance LDR xuất phát cho đèn trắng cường độ I (sau đó đo pixel và chỉnh).

    model: 'linear-lit' (URP Lit / Standard, project Linear) π·0.96·I;
           'standard-gamma' (Standard, project Gamma) π·(0.78·I)²;
           'lambert-gamma' (Legacy Diffuse / Lambert, project Gamma) π·I²;
           'custom' (effect tự viết không chia π) I.
    """
    i = float(intensity)
    if model == 'linear-lit':
        return math.pi * KD_LINEAR * i
    if model == 'standard-gamma':
        return math.pi * (KD_STANDARD_GAMMA * i) ** 2
    if model == 'lambert-gamma':
        return math.pi * i * i
    if model == 'custom':
        return i
    raise cli.UserError(f'mô hình ánh sáng không hợp lệ: {model} (chọn trong {", ".join(LIGHT_MODELS)})')


def ambient_k(model):
    """§5.6: hệ số k của ambient: Lambert/Legacy Diffuse 1; URP Lit / Standard (Linear) 0.96; Standard (Gamma) 0.61."""
    if model in ('lambert-gamma', 'custom'):
        return 1.0
    if model == 'linear-lit':
        return KD_LINEAR
    if model == 'standard-gamma':
        return 0.61
    raise cli.UserError(f'mô hình ánh sáng không hợp lệ: {model} (chọn trong {", ".join(LIGHT_MODELS)})')


def flat_ambient(sky, k):
    """§5.6, Flat (m_AmbientMode 3): skyColor = groundAlbedo = k × m_AmbientSkyColor² (từng kênh, 0–1)."""
    return tuple(min(1.0, k * v * v) for v in _rgb(sky))


def trilight_ambient(sky, equator, ground, k):
    """§5.6, Trilight (m_AmbientMode 1): sky = k·Sky², ground = k·Ground², rồi dời cả hai để trung bình
    bằng k·Equator² (Cocos không có equator; mặt đứng nhận trung bình sky/ground). Kẹp 0..1; đo lại mặt đứng.

    Trả (skyColor, groundAlbedo), mỗi cái là tuple 0–1.
    """
    s = [k * v * v for v in _rgb(sky)]
    g = [k * v * v for v in _rgb(ground)]
    e = [k * v * v for v in _rgb(equator)]
    sky_out, ground_out = [], []
    for si, gi, ei in zip(s, g, e):
        d = ei - (si + gi) / 2.0
        sky_out.append(min(1.0, max(0.0, si + d)))
        ground_out.append(min(1.0, max(0.0, gi + d)))
    return tuple(sky_out), tuple(ground_out)


def hemisphere_ambient(sky_color, ground_albedo, normal_y):
    """§5.6: ambient Cocos tại pháp tuyến có thành phần y = n.y: mix(sky, ground, 0.5 − 0.5·n.y) (từng kênh)."""
    t = 0.5 - 0.5 * float(normal_y)
    return tuple(a * (1.0 - t) + b * t for a, b in zip(_rgb(sky_color), _rgb(ground_albedo)))


def cocos_lit_display(albedo, ambient, light=0.0, illuminance=0.0, ndotl=1.0):
    """§5 + §5.6: màu hiển thị 0–1 của builtin-standard LDR (metallic 0, bỏ specular), một kênh:
    albedo · sqrt(ambient·skyIllum + light·illuminance·NdotL / π), với skyIllum = 1.

    `albedo` là giá trị hiển thị (Cocos tự giải mã x² rồi xuất sqrt), `ambient` và `light` là giá trị đã
    chép vào Cocos (tức đã bình phương nếu lấy từ Unity).
    """
    v = float(ambient) * SKY_ILLUM_LDR + float(light) * float(illuminance) * max(0.0, float(ndotl)) / math.pi
    return float(albedo) * math.sqrt(max(0.0, v))


def fit_from_measure(d_up, d_down, d_light, light_normal_y):
    """§5.6 "Fit chính xác": từ pixel đo (D = pixel Unity / albedo, 0–1, từng kênh) suy ra tham số Cocos.

    d_up: mặt quay lên không nhận đèn trực tiếp; d_down: mặt quay xuống; d_light: mặt vuông góc hướng đèn,
    pháp tuyến có thành phần y = light_normal_y.
      skyColor = D_up², groundAlbedo = D_down², D_L0² = mix(D_up², D_down², 0.5 − 0.5·n.y),
      lightColor × illuminance / π = D_L² − D_L0²,
      illuminance = π × max_kênh(D_L² − D_L0²), lightColor = (D_L² − D_L0²) / max_kênh × 255.
    Trả dict: sky_color, ground_albedo (0–1), illuminance (LDR), light_color (0–255).
    """
    up = [v * v for v in _rgb(d_up)]
    down = [v * v for v in _rgb(d_down)]
    l0 = hemisphere_ambient(up, down, light_normal_y)
    direct = [max(0.0, v * v - a) for v, a in zip(_rgb(d_light), l0)]
    m = max(direct)
    if m <= 0.0:
        lc, illum = (0, 0, 0), 0.0
    else:
        lc, illum = tuple(to255(v / m) for v in direct), math.pi * m
    return {'sky_color': tuple(up), 'ground_albedo': tuple(down), 'illuminance': illum, 'light_color': lc}
