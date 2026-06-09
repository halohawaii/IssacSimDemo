# -*- coding: utf-8 -*-
"""Red + blue fluid mix -> purple (global Isosurface color). English console only.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/liquid_mix_color.py", encoding="utf-8").read())
  liquid_mix_start("fast")
  liquid_mix_stop()
  liquid_mix_help()
"""

from __future__ import annotations

import omni.kit.app
import omni.timeline
import omni.usd
from pxr import Gf, Sdf, UsdGeom, UsdShade

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

SET_A = "/World/p1/ParticleSet"
SET_B = "/World/p1_01/ParticleSet"
SHADER_PATH = "/World/p1/Looks/OmniSurface_Honey/Shader"

UPDATE_INTERVAL = 30
MAX_SAMPLES = 16
MIX_RADIUS = 5.0
SEPARATION_DIST = 15.0
MIX_START = 0.18

COLOR_RED = Gf.Vec3f(0.95, 0.08, 0.06)
COLOR_BLUE = Gf.Vec3f(0.08, 0.18, 0.95)
COLOR_PURPLE = Gf.Vec3f(0.52, 0.08, 0.62)

SHADER_COLOR_INPUTS = (
    "specular_transmission_color",
    "specular_transmission_scattering_color",
)

_subscription = None
_frame_counter = 0
_shader = None
_mode = "fast"
_last_color = COLOR_RED


def liquid_mix_help() -> None:
    print(
        """
=== Two jars: red AND blue (no mix script) ===
1. ParticleSystem -> disable Isosurface
2. Duplicate Looks: Honey_Red, Honey_Blue; set transmission colors
3. Bind Red -> p1/ParticleSet, Blue -> p1_01/ParticleSet
4. Do NOT run liquid_mix_start

=== Same jar: mix -> purple ===
1. Isosurface ON, one material on ParticleSystem
2. liquid_mix_start("fast")
"""
    )


def _lerp3(a: Gf.Vec3f, b: Gf.Vec3f, t: float) -> Gf.Vec3f:
    t = max(0.0, min(1.0, t))
    return Gf.Vec3f(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _get_positions(stage, path: str):
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return None
    points = UsdGeom.Points(prim)
    if points:
        pos = points.GetPointsAttr().Get()
        if pos:
            return pos
    inst = UsdGeom.PointInstancer(prim)
    if inst:
        pos = inst.GetPositionsAttr().Get()
        if pos:
            return pos
    return None


def _subsample(positions, max_samples: int):
    n = len(positions)
    if n == 0:
        return []
    if n <= max_samples:
        return list(positions)
    step = max(1, n // max_samples)
    return [positions[i] for i in range(0, n, step)][:max_samples]


def _centroid(positions) -> Gf.Vec3f:
    if not positions:
        return Gf.Vec3f(0.0, 0.0, 0.0)
    sx = sy = sz = 0.0
    for p in positions:
        sx += p[0]
        sy += p[1]
        sz += p[2]
    inv = 1.0 / len(positions)
    return Gf.Vec3f(sx * inv, sy * inv, sz * inv)


def _dist3(a: Gf.Vec3f, b: Gf.Vec3f) -> float:
    dx, dy, dz = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return (dx * dx + dy * dy + dz * dz) ** 0.5


def _mix_ratio_capped(pos_a, pos_b, radius: float) -> float:
    sa = _subsample(pos_a, MAX_SAMPLES)
    sb = _subsample(pos_b, MAX_SAMPLES)
    if not sa or not sb:
        return 0.0
    r2 = radius * radius
    if _HAS_NUMPY:
        a = np.asarray([[p[0], p[1], p[2]] for p in sa], dtype=np.float32)
        b = np.asarray([[p[0], p[1], p[2]] for p in sb], dtype=np.float32)
        diff = a[:, None, :] - b[None, :, :]
        return float(np.mean(np.min(np.sum(diff * diff, axis=2), axis=1) <= r2))
    mixed = 0
    for pa in sa:
        for pb in sb:
            dx, dy, dz = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
            if dx * dx + dy * dy + dz * dz <= r2:
                mixed += 1
                break
    return mixed / len(sa)


def _dominant_color(na: int, nb: int) -> Gf.Vec3f:
    global _last_color
    if nb > na * 1.15:
        _last_color = COLOR_BLUE
    elif na > nb * 1.15:
        _last_color = COLOR_RED
    return _last_color


def _set_shader_color(shader: UsdShade.Shader, color: Gf.Vec3f) -> None:
    for name in SHADER_COLOR_INPUTS:
        inp = shader.GetInput(name)
        if inp:
            inp.Set(color)


def _resolve_shader(stage):
    global _shader
    if _shader:
        return _shader
    shader = UsdShade.Shader.Get(stage, Sdf.Path(SHADER_PATH))
    if not shader:
        raise RuntimeError(f"Shader not found: {SHADER_PATH}")
    _shader = shader
    return _shader


def liquid_mix_update() -> None:
    global _last_color
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        return

    pos_a = _get_positions(stage, SET_A)
    pos_b = _get_positions(stage, SET_B)
    na = len(pos_a) if pos_a else 0
    nb = len(pos_b) if pos_b else 0

    if na == 0 and nb == 0:
        return
    if na == 0:
        _set_shader_color(_resolve_shader(stage), COLOR_BLUE)
        _last_color = COLOR_BLUE
        return
    if nb == 0:
        _set_shader_color(_resolve_shader(stage), COLOR_RED)
        _last_color = COLOR_RED
        return

    if _mode == "fast":
        ca, cb = _centroid(pos_a), _centroid(pos_b)
        dist = _dist3(ca, cb)
        mix = _smooth(max(0.0, 1.0 - dist / max(SEPARATION_DIST, 0.001))) if dist < SEPARATION_DIST * 1.2 else 0.0
        mix = max(mix, _mix_ratio_capped(pos_a, pos_b, MIX_RADIUS) * 0.5)
    else:
        mix = max(_mix_ratio_capped(pos_a, pos_b, MIX_RADIUS), _mix_ratio_capped(pos_b, pos_a, MIX_RADIUS))
        mix = _smooth(mix)

    if mix < MIX_START:
        final = _dominant_color(na, nb)
    else:
        t = _smooth((mix - MIX_START) / max(1.0 - MIX_START, 0.001))
        final = _lerp3(_last_color, COLOR_PURPLE, t)

    _set_shader_color(_resolve_shader(stage), final)
    _last_color = final


def _on_update(_event) -> None:
    global _frame_counter
    if not omni.timeline.get_timeline_interface().is_playing():
        return
    _frame_counter += 1
    if _frame_counter % UPDATE_INTERVAL != 0:
        return
    liquid_mix_update()


def liquid_mix_start(mode: str = "fast") -> None:
    global _subscription, _frame_counter, _shader, _mode, _last_color
    _mode = mode if mode in ("normal", "fast") else "fast"
    _frame_counter = 0
    _shader = None
    _last_color = COLOR_RED
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")
    _resolve_shader(stage)
    if _subscription is None:
        _subscription = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
            _on_update, name="liquid_mix_color"
        )
    print(f"liquid_mix_start mode={_mode}  SET_A=red SET_B=blue  purple after contact")


def liquid_mix_stop() -> None:
    global _subscription, _shader
    _subscription = None
    _shader = None
    print("liquid_mix_color stopped")
