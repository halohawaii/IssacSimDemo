# -*- coding: utf-8 -*-
"""Red + blue isosurface -> instant full purple on contact (lightweight).

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/liquid_mix_dual_color.py", encoding="utf-8").read())
  dual_mix_start("fast")
  dual_mix_stop()

Keep Play while running. Uses subsampled contact check (no per-particle overlay).
"""

from __future__ import annotations

import carb
import omni.kit.app
import omni.timeline
import omni.usd
from pxr import Gf, Sdf, UsdGeom, UsdShade

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

PS_A = "/World/p1/ParticleSystem"
PS_B = "/World/p1_01/ParticleSystem_01"
SET_A = "/World/p1/ParticleSet"
SET_B = "/World/p1_01/ParticleSet"

SHADER_A = "/World/p1/Looks/OmniSurface_Honey1/Shader"
SHADER_B = "/World/p1_01/Looks/OmniSurface_Honey2/Shader"

UPDATE_INTERVAL = 15
MAX_SAMPLES = 16
CONTACT_RADIUS = 6.0

COLOR_RED = Gf.Vec3f(0.95, 0.08, 0.06)
COLOR_BLUE = Gf.Vec3f(0.08, 0.18, 0.95)
COLOR_PURPLE = Gf.Vec3f(0.52, 0.08, 0.62)

COLOR_INPUT_NAMES = (
    "specular_transmission_color",
    "specular_transmission_scattering_color",
    "diffuse_reflection_color",
)

_subscription = None
_frame_counter = 0
_mode = "fast"
_debug = False
_shader_paths: tuple[str, str] | None = None
_contact_active = False


def _enable_usd_sync():
    carb.settings.get_settings().set_bool("/physics/updateToUsd", True)


def _shader_from_particle_system(stage, ps_path: str) -> str | None:
    prim = stage.GetPrimAtPath(ps_path)
    if not prim or not prim.IsValid():
        return None
    material, _rel = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if not material:
        return None
    mat_path = material.GetPath()
    for child in stage.GetPrimAtPath(mat_path).GetChildren():
        if child.IsA(UsdShade.Shader):
            return str(child.GetPath())
    shader = UsdShade.Shader.Get(stage, mat_path.AppendPath("Shader"))
    if shader:
        return str(shader.GetPath())
    return None


def _resolve_shader_paths(stage) -> tuple[str, str]:
    global _shader_paths
    if _shader_paths:
        return _shader_paths
    sa = _shader_from_particle_system(stage, PS_A) or SHADER_A
    sb = _shader_from_particle_system(stage, PS_B) or SHADER_B
    _shader_paths = (sa, sb)
    print(f"[shader A] {sa}")
    print(f"[shader B] {sb}")
    return _shader_paths


def _apply_color(stage, shader_path: str, color: Gf.Vec3f) -> bool:
    sh = UsdShade.Shader.Get(stage, Sdf.Path(shader_path))
    if not sh:
        return False
    ok = False
    for name in COLOR_INPUT_NAMES:
        inp = sh.GetInput(name)
        if inp:
            inp.Set(color)
            ok = True
    if not ok:
        for inp in sh.GetInputs():
            if inp.GetTypeName() == "color3f":
                inp.Set(color)
                ok = True
    return ok


def _get_positions(stage, path: str):
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return None
    if prim.IsA(UsdGeom.Points):
        return UsdGeom.Points(prim).GetPointsAttr().Get()
    if prim.IsA(UsdGeom.PointInstancer):
        return UsdGeom.PointInstancer(prim).GetPositionsAttr().Get()
    return None


def _subsample(positions, max_samples: int):
    n = len(positions)
    if n == 0:
        return []
    if n <= max_samples:
        return list(positions)
    step = max(1, n // max_samples)
    return [positions[i] for i in range(0, n, step)][:max_samples]


def _has_contact(pos_a, pos_b, radius: float) -> bool:
    sa = _subsample(pos_a, MAX_SAMPLES)
    sb = _subsample(pos_b, MAX_SAMPLES)
    if not sa or not sb:
        return False
    r2 = radius * radius
    if _HAS_NUMPY:
        a = np.asarray([[p[0], p[1], p[2]] for p in sa], dtype=np.float32)
        b = np.asarray([[p[0], p[1], p[2]] for p in sb], dtype=np.float32)
        diff = a[:, None, :] - b[None, :, :]
        return bool(np.any(np.sum(diff * diff, axis=2) <= r2))
    for pa in sa:
        for pb in sb:
            dx, dy, dz = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
            if dx * dx + dy * dy + dz * dz <= r2:
                return True
    return False


def dual_mix_update() -> bool:
    global _contact_active
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        return False

    sa_path, sb_path = _resolve_shader_paths(stage)
    pos_a = _get_positions(stage, SET_A)
    pos_b = _get_positions(stage, SET_B)

    if not pos_a and not pos_b:
        return False
    if not pos_a:
        _apply_color(stage, sb_path, COLOR_BLUE)
        _contact_active = False
        return False
    if not pos_b:
        _apply_color(stage, sa_path, COLOR_RED)
        _contact_active = False
        return False

    contact = _has_contact(pos_a, pos_b, CONTACT_RADIUS)
    _contact_active = contact
    if contact:
        _apply_color(stage, sa_path, COLOR_PURPLE)
        _apply_color(stage, sb_path, COLOR_PURPLE)
    else:
        _apply_color(stage, sa_path, COLOR_RED)
        _apply_color(stage, sb_path, COLOR_BLUE)

    if _debug:
        print(f"contact={contact}  samples={MAX_SAMPLES}  radius={CONTACT_RADIUS}")
    return contact


def _on_update(_event) -> None:
    global _frame_counter
    _frame_counter += 1
    if _frame_counter % UPDATE_INTERVAL != 0:
        return
    dual_mix_update()


def dual_mix_debug() -> None:
    global _debug
    _debug = True
    _enable_usd_sync()
    contact = dual_mix_update()
    print(f"dual_mix_debug contact={contact}")


def dual_mix_force_purple() -> None:
    stage = omni.usd.get_context().get_stage()
    sa, sb = _resolve_shader_paths(stage)
    ok_a = _apply_color(stage, sa, COLOR_PURPLE)
    ok_b = _apply_color(stage, sb, COLOR_PURPLE)
    print(f"force purple: A={ok_a} B={ok_b}")


def dual_mix_start(mode: str = "fast") -> None:
    global _subscription, _frame_counter, _mode, _debug, _shader_paths, _contact_active
    _mode = mode if mode in ("normal", "fast") else "fast"
    _debug = False
    _frame_counter = 0
    _shader_paths = None
    _contact_active = False
    _enable_usd_sync()

    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")

    sa, sb = _resolve_shader_paths(stage)
    _apply_color(stage, sa, COLOR_RED)
    _apply_color(stage, sb, COLOR_BLUE)

    playing = omni.timeline.get_timeline_interface().is_playing()
    if not playing:
        print("[WARN] Timeline STOPPED - enable Play for live color updates")

    if _subscription is None:
        _subscription = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
            _on_update, name="dual_liquid_mix"
        )
    dual_mix_update()
    print("dual_mix_start: instant full purple on contact (both isosurfaces)")
    print(f"  mode={_mode}  CONTACT_RADIUS={CONTACT_RADIUS}  UPDATE_INTERVAL={UPDATE_INTERVAL}")


def dual_mix_stop() -> None:
    global _subscription, _shader_paths, _debug, _contact_active
    _subscription = None
    _shader_paths = None
    _debug = False
    _contact_active = False
    print("dual_mix stopped")
