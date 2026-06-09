# -*- coding: utf-8 -*-
"""Mix contact -> precipitation: solid grains sink, liquid becomes pale supernatant.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_precipitate_liquid.py", encoding="utf-8").read())
  setup_precipitate_liquid()

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/liquid_precipitate_mix.py", encoding="utf-8").read())
  precipitate_start()
  precipitate_stop()

Keep Play. Edit paths at top for your new USD scene.
"""

from __future__ import annotations

import carb
import omni.kit.app
import omni.timeline
import omni.usd
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdShade

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

# --- edit for your scene (same PS as both fluids) ---
PS_A = "/World/p1/ParticleSystem"
SET_A = "/World/p1/ParticleSet"
SET_B = "/World/p1_01/ParticleSet"
SEDIMENT_SET = "/World/p1/SedimentSet"

SHADER_A = "/World/p1/Looks/OmniSurface_Honey1/Shader"
SHADER_B = "/World/p1_01/Looks/OmniSurface_Honey2/Shader"

UPDATE_INTERVAL = 15
CONTACT_RADIUS = 6.0
MAX_SAMPLES = 16

# liquid after reaction (clear purple supernatant)
COLOR_SUPER = Gf.Vec3f(0.75, 0.55, 0.92)
SUPER_TRANSMISSION = 1.0
SUPER_SCATTERING = 0.08

COLOR_INPUTS = (
    "specular_transmission_color",
    "specular_transmission_scattering_color",
    "diffuse_reflection_color",
)

_subscription = None
_frame_counter = 0
_triggered = False
_shader_paths: tuple[str, str] | None = None


def _enable_usd_sync():
    carb.settings.get_settings().set_bool("/physics/updateToUsd", True)


def _shader_from_ps(stage, ps_path: str) -> str | None:
    prim = stage.GetPrimAtPath(ps_path)
    if not prim:
        return None
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if not material:
        return None
    mp = material.GetPath()
    for ch in stage.GetPrimAtPath(mp).GetChildren():
        if ch.IsA(UsdShade.Shader):
            return str(ch.GetPath())
    sh = UsdShade.Shader.Get(stage, mp.AppendPath("Shader"))
    return str(sh.GetPath()) if sh else None


def _resolve_shaders(stage) -> tuple[str, str]:
    global _shader_paths
    if _shader_paths:
        return _shader_paths
    sa = _shader_from_ps(stage, PS_A) or SHADER_A
    sb = _shader_from_ps(stage, PS_B) or SHADER_B
    _shader_paths = (sa, sb)
    print(f"[shader A] {sa}")
    print(f"[shader B] {sb}")
    return _shader_paths


def _set_shader(stage, path: str, color: Gf.Vec3f) -> None:
    sh = UsdShade.Shader.Get(stage, Sdf.Path(path))
    if not sh:
        return
    for name in COLOR_INPUTS:
        inp = sh.GetInput(name)
        if inp:
            inp.Set(color)
    tw = sh.GetInput("specular_transmission_weight")
    if tw:
        tw.Set(SUPER_TRANSMISSION)
    sw = sh.GetInput("specular_transmission_scattering_weight")
    if sw:
        sw.Set(SUPER_SCATTERING)


def _get_positions(stage, path: str):
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return None
    if prim.IsA(UsdGeom.Points):
        return UsdGeom.Points(prim).GetPointsAttr().Get()
    if prim.IsA(UsdGeom.PointInstancer):
        return UsdGeom.PointInstancer(prim).GetPositionsAttr().Get()
    return None


def _subsample(positions, max_n: int):
    n = len(positions)
    if n <= max_n:
        return list(positions)
    step = max(1, n // max_n)
    return [positions[i] for i in range(0, n, step)][:max_n]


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


def _enable_sediment(stage) -> None:
    prim = stage.GetPrimAtPath(SEDIMENT_SET)
    if not prim or not prim.IsValid():
        print(f"[ERR] missing {SEDIMENT_SET} — run setup_precipitate_liquid()")
        return
    if prim.HasAPI(PhysxSchema.PhysxParticleAPI):
        PhysxSchema.PhysxParticleAPI(prim).CreateParticleEnabledAttr().Set(True)
    UsdGeom.Imageable(prim).MakeVisible()
    print(f"[OK] sediment enabled: {SEDIMENT_SET}")


def _trigger_precipitation(stage) -> None:
    global _triggered
    if _triggered:
        return
    _triggered = True
    sa, sb = _resolve_shaders(stage)
    _set_shader(stage, sa, COLOR_SUPER)
    _set_shader(stage, sb, COLOR_SUPER)
    _enable_sediment(stage)
    print("[OK] precipitation triggered: supernatant + sinking grains")


def precipitate_update() -> bool:
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        return False
    if _triggered:
        return True

    pos_a = _get_positions(stage, SET_A)
    pos_b = _get_positions(stage, SET_B)
    if not pos_a or not pos_b:
        return False

    if _has_contact(pos_a, pos_b, CONTACT_RADIUS):
        _trigger_precipitation(stage)
        return True
    return False


def _on_update(_event) -> None:
    global _frame_counter
    _frame_counter += 1
    if _frame_counter % UPDATE_INTERVAL != 0:
        return
    precipitate_update()


def precipitate_start() -> None:
    global _subscription, _frame_counter, _triggered, _shader_paths
    _frame_counter = 0
    _triggered = False
    _shader_paths = None
    _enable_usd_sync()

    if _subscription is None:
        _subscription = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
            _on_update, name="liquid_precipitate"
        )
    precipitate_update()
    print("precipitate_start: on mix -> sediment + pale liquid (once)")
    print(f"  SET_A={SET_A}  SET_B={SET_B}  SEDIMENT={SEDIMENT_SET}")


def precipitate_stop() -> None:
    global _subscription, _shader_paths, _triggered
    _subscription = None
    _shader_paths = None
    _triggered = False
    print("precipitate stopped")


def precipitate_force() -> None:
    """Test without waiting for contact."""
    stage = omni.usd.get_context().get_stage()
    if stage:
        _trigger_precipitation(stage)
