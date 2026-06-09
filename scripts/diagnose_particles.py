# -*- coding: utf-8 -*-
"""Particle visibility diagnostic. Console output is English only (avoid mojibake on Windows).

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/diagnose_particles.py", encoding="utf-8").read())
  diagnose_particles()
  await play_and_diagnose(120)
"""

from __future__ import annotations

import carb
import omni.kit.app
import omni.timeline
import omni.usd
from pxr import PhysxSchema, UsdGeom, UsdPhysics

PARTICLE_SYSTEM = "/World/p1/ParticleSystem"
PHYSICS_SCENE = "/World/p1/PhysicsScene"


def _find_particle_sets(stage):
    return [str(p.GetPath()) for p in stage.Traverse() if p.HasAPI(PhysxSchema.PhysxParticleSetAPI)]


def _find_physics_scene(stage):
    for prim in stage.Traverse():
        if prim.IsA(UsdPhysics.Scene):
            return str(prim.GetPath())
    return None


def _count_points(stage, path: str) -> tuple[int, str]:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return -1, "missing"
    if prim.IsA(UsdGeom.Points):
        pos = UsdGeom.Points(prim).GetPointsAttr().Get()
        return (len(pos) if pos else 0), "Points"
    if prim.IsA(UsdGeom.PointInstancer):
        pos = UsdGeom.PointInstancer(prim).GetPositionsAttr().Get()
        return (len(pos) if pos else 0), "PointInstancer"
    return -1, prim.GetTypeName()


def _visibility(prim) -> str:
    img = UsdGeom.Imageable(prim)
    return str(img.ComputeVisibility()) if img else "?"


def _enable_viz_and_usd():
    s = carb.settings.get_settings()
    s.set_int("/persistent/physics/visualizationDisplayParticles", 2)
    s.set_bool("/persistent/physics/visualizationDisplayParticlesShowParticleSetParticles", True)
    s.set_bool("/persistent/physics/visualizationDisplayParticlesShowFluidSurface", True)
    s.set_bool("/physics/updateToUsd", True)


def diagnose_particles() -> None:
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        print("[ERR] No stage open")
        return

    playing = omni.timeline.get_timeline_interface().is_playing()
    print(f"=== Particle diagnostic  playing={playing} ===")
    _enable_viz_and_usd()
    print("[OK] updateToUsd + particle viz All + Fluid Surface")

    scene = stage.GetPrimAtPath(PHYSICS_SCENE)
    if not scene or not scene.IsValid():
        alt = _find_physics_scene(stage)
        print(f"[WARN] No {PHYSICS_SCENE}" + (f", found {alt}" if alt else ", no PhysicsScene in stage"))
    else:
        print(f"[OK] PhysicsScene: {PHYSICS_SCENE}")

    ps = stage.GetPrimAtPath(PARTICLE_SYSTEM)
    if not ps or not ps.IsValid():
        print(f"[ERR] Missing ParticleSystem: {PARTICLE_SYSTEM}")
    else:
        print(f"[OK] ParticleSystem: {PARTICLE_SYSTEM}")
        if ps.HasAPI(PhysxSchema.PhysxParticleIsosurfaceAPI):
            en = PhysxSchema.PhysxParticleIsosurfaceAPI(ps).GetIsosurfaceEnabledAttr().Get()
            print(f"     Isosurface enabled={en}  (OFF=no fluid surface; ON=Honey-like liquid)")
        else:
            print("     No Isosurface API on ParticleSystem")

    sets = _find_particle_sets(stage)
    if not sets:
        print("[ERR] No ParticleSet (PhysxParticleSetAPI) in stage")
        return

    print(f"--- {len(sets)} ParticleSet(s) ---")
    for path in sets:
        n, typ = _count_points(stage, path)
        prim = stage.GetPrimAtPath(path)
        vis = _visibility(prim) if prim else "?"
        rel = ""
        if prim and prim.HasAPI(PhysxSchema.PhysxParticleAPI):
            targets = PhysxSchema.PhysxParticleAPI(prim).GetParticleSystemRel().GetTargets()
            rel = ", ".join(str(t) for t in targets) if targets else "(none)"
        print(f"  {path}")
        print(f"    type={typ}  count={n}  visibility={vis}")
        print(f"    particleSystem -> {rel}")
        if n == 0:
            print("    [WARN] count=0: Play and wait for Particle Sampler")

    samplers = [str(p.GetPath()) for p in stage.Traverse() if p.HasAPI(PhysxSchema.PhysxParticleSamplingAPI)]
    if samplers:
        print(f"--- {len(samplers)} Particle Sampler(s) ---")
        for p in samplers:
            api = PhysxSchema.PhysxParticleSamplingAPI(stage.GetPrimAtPath(p))
            print(f"  {p} -> {list(api.GetParticlesRel().GetTargets())}")
    else:
        print("[WARN] No Particle Sampler; particles will not auto-generate")

    print("")
    print("Next steps:")
    print("  1. count=0: Stop -> Play 3-5s; check Sampler Target -> ParticleSet")
    print("  2. count>0 but invisible: enable Isosurface on ParticleSystem")
    print("  3. Show -> Physics -> Particles -> All")


async def play_and_diagnose(steps: int = 120):
    tl = omni.timeline.get_timeline_interface()
    tl.stop()
    for _ in range(3):
        await omni.kit.app.get_app().next_update_async()
    tl.play()
    print(f"Playing, wait {steps} frames...")
    for _ in range(steps):
        await omni.kit.app.get_app().next_update_async()
    diagnose_particles()


diagnose_particles()
