# -*- coding: utf-8 -*-
"""Dual liquid: red jar + blue jar (each Isosurface), mix -> purple shaders.

Architecture:
  p1/ParticleSystem  + p1/ParticleSet   + RED material   + Isosurface ON
  p1_01/ParticleSystem + p1_01/ParticleSet + BLUE material + Isosurface ON

  (Do NOT share one ParticleSystem if you want two colors as liquid.)

Setup (once, after scene is built):
  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_dual_liquid.py", encoding="utf-8").read())
  setup_dual_liquid()

While playing / mixing:
  exec(open(r"d:/portfolio/IssacSimDemo/scripts/liquid_mix_dual_color.py", encoding="utf-8").read())
  dual_mix_start("fast")
  dual_mix_stop()
"""

import omni.kit.commands
import omni.usd
from pxr import Gf, PhysxSchema, UsdGeom, UsdShade

# --- edit paths if needed ---
PS_A = "/World/p1/ParticleSystem"
PS_B = "/World/p1_01/ParticleSystem_01"
SET_A = "/World/p1/ParticleSet"
SET_B = "/World/p1_01/ParticleSet"
MAT_A = "/World/p1/Looks/OmniSurface_Honey1/Shader"
MAT_B = "/World/p1_01/Looks/OmniSurface_Honey2/Shader"

COLOR_RED = Gf.Vec3f(0.95, 0.08, 0.06)
COLOR_BLUE = Gf.Vec3f(0.08, 0.18, 0.95)

SHADER_INPUTS = ("specular_transmission_color", "specular_transmission_scattering_color")


def _set_shader_color(shader_path: str, color: Gf.Vec3f) -> None:
    stage = omni.usd.get_context().get_stage()
    shader = UsdShade.Shader.Get(stage, shader_path)
    if not shader:
        print(f"[WARN] Shader not found: {shader_path}")
        return
    for name in SHADER_INPUTS:
        inp = shader.GetInput(name)
        if inp:
            inp.Set(color)
    print(f"[OK] {shader_path} -> ({color[0]:.2f}, {color[1]:.2f}, {color[2]:.2f})")


def _bind_material(ps_path: str, mat_path: str) -> None:
    mat_prim = mat_path.rsplit("/", 1)[0]
    omni.kit.commands.execute(
        "BindMaterialCommand",
        prim_path=ps_path,
        material_path=mat_prim,
        strength=None,
    )
    print(f"[OK] Bound {mat_prim} -> {ps_path}")


def _enable_isosurface(ps_path: str) -> None:
    stage = omni.usd.get_context().get_stage()
    prim = stage.GetPrimAtPath(ps_path)
    if not prim or not prim.IsValid():
        print(f"[ERR] Missing: {ps_path}")
        return
    if not prim.HasAPI(PhysxSchema.PhysxParticleIsosurfaceAPI):
        PhysxSchema.PhysxParticleIsosurfaceAPI.Apply(prim)
    api = PhysxSchema.PhysxParticleIsosurfaceAPI(prim)
    api.CreateIsosurfaceEnabledAttr().Set(True)
    print(f"[OK] Isosurface ON: {ps_path}")


def _link_set_to_system(set_path: str, ps_path: str) -> None:
    stage = omni.usd.get_context().get_stage()
    prim = stage.GetPrimAtPath(set_path)
    if not prim or not prim.IsValid():
        print(f"[ERR] Missing: {set_path}")
        return
    PhysxSchema.PhysxParticleAPI(prim).CreateParticleSystemRel().SetTargets([ps_path])
    img = UsdGeom.Imageable(prim)
    if img:
        img.MakeVisible()
    print(f"[OK] {set_path} -> particleSystem {ps_path}, visible")


def setup_dual_liquid() -> None:
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")

    print("=== setup_dual_liquid ===")
    print("Split check: SET_A must use PS_A only, SET_B must use PS_B only.")
    print("If both sets still point to the same ParticleSystem, fix in Property panel first.\n")

    if PS_A == PS_B:
        raise RuntimeError("PS_A and PS_B must be different paths")

    _link_set_to_system(SET_A, PS_A)
    _link_set_to_system(SET_B, PS_B)
    _enable_isosurface(PS_A)
    _enable_isosurface(PS_B)
    _bind_material(PS_A, MAT_A)
    _bind_material(PS_B, MAT_B)
    _set_shader_color(MAT_A, COLOR_RED)
    _set_shader_color(MAT_B, COLOR_BLUE)

    print("")
    print("Done. Stop -> Play.")
    print("Then run liquid_mix_dual_color.py -> dual_mix_start('fast') when pouring together.")


def dual_liquid_help() -> None:
    print(
        """
MANUAL (if p1_01 still shares p1 ParticleSystem):
  1. Duplicate: copy p1/ParticleSystem -> p1_01/ParticleSystem (or create new)
  2. p1_01/ParticleSet -> Particle System target = p1_01/ParticleSystem ONLY
  3. p1/ParticleSet -> p1/ParticleSystem ONLY
  4. Run setup_dual_liquid()
  5. Play; run dual_mix_start('fast') before/during pour into same jar

LIMIT: two systems may interpenetrate slightly when mixed; visuals -> purple via script.
"""
    )
