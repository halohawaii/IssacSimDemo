# -*- coding: utf-8 -*-
"""Unhide ParticleSet prims (diagnostic showed visibility=invisible).

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/fix_particle_visible.py", encoding="utf-8").read())
  fix_particle_visible()
  make_particle_sets_visible()
  enable_isosurface(True)   # optional: fluid surface back
"""

import carb
import omni.usd
from pxr import PhysxSchema, UsdGeom

SET_PATHS = [
    "/World/p1/ParticleSet",
    "/World/p1_01/ParticleSet",
]
PARTICLE_SYSTEM = "/World/p1/ParticleSystem"


def _enable_physics_particle_viz():
    settings = carb.settings.get_settings()
    settings.set_int("/persistent/physics/visualizationDisplayParticles", 2)
    settings.set_bool("/persistent/physics/visualizationDisplayParticlesShowParticleSetParticles", True)
    settings.set_bool("/persistent/physics/visualizationDisplayParticlesShowFluidSurface", True)
    settings.set_bool("/physics/updateToUsd", True)


def make_particle_sets_visible() -> None:
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")

    for path in SET_PATHS:
        prim = stage.GetPrimAtPath(path)
        if not prim or not prim.IsValid():
            print(f"[SKIP] Not found: {path}")
            continue
        img = UsdGeom.Imageable(prim)
        if not img:
            continue
        vis = img.ComputeVisibility()
        img.MakeVisible()
        print(f"[OK] {path}  was={vis}  now=visible")

    # Also unhide sampler cylinders if hidden
    for path in ("/World/p1/Cylinder", "/World/p1_01/Cylinder"):
        prim = stage.GetPrimAtPath(path)
        if prim and prim.IsValid():
            UsdGeom.Imageable(prim).MakeVisible()


def enable_isosurface(on: bool = True) -> None:
    stage = omni.usd.get_context().get_stage()
    prim = stage.GetPrimAtPath(PARTICLE_SYSTEM)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"Not found: {PARTICLE_SYSTEM}")
    if not prim.HasAPI(PhysxSchema.PhysxParticleIsosurfaceAPI):
        PhysxSchema.PhysxParticleIsosurfaceAPI.Apply(prim)
    api = PhysxSchema.PhysxParticleIsosurfaceAPI(prim)
    api.CreateIsosurfaceEnabledAttr().Set(on)
    print(f"[OK] ParticleSystem Isosurface enabled={on}")


def fix_particle_visible() -> None:
    _enable_physics_particle_viz()
    print("[OK] Physics viz All + updateToUsd")
    make_particle_sets_visible()
    print("")
    print("Next: Play. For Honey-like surface run: enable_isosurface(True)")
    print("For red/blue per set: Isosurface OFF + material on each ParticleSet (limited)")


make_particle_sets_visible()
