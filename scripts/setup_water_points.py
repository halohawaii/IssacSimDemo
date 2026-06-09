# -*- coding: utf-8 -*-
"""Create WaterPoints particle set. English console output only.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_water_points.py", encoding="utf-8").read())
"""

import omni.usd
from pxr import PhysxSchema, UsdGeom

PARTICLE_SYSTEM = "/World/ParticleSystem"
POINTS_PATH = "/World/WaterPoints"

stage = omni.usd.get_context().get_stage()
if stage is None:
    raise RuntimeError("No stage open. File -> New or open a scene first.")

if not stage.GetPrimAtPath(PARTICLE_SYSTEM):
    raise RuntimeError(f"Missing {PARTICLE_SYSTEM}. Create Physics -> Particle System first.")

if stage.GetPrimAtPath(POINTS_PATH):
    print(f"Exists: {POINTS_PATH}, skip create")
else:
    points = UsdGeom.Points.Define(stage, POINTS_PATH)
    PhysxSchema.PhysxParticleSetAPI.Apply(points.GetPrim())
    PhysxSchema.PhysxParticleAPI(points.GetPrim()).CreateParticleSystemRel().SetTargets([PARTICLE_SYSTEM])
    PhysxSchema.PhysxParticleSetAPI(points.GetPrim()).CreateFluidAttr(True)
    print(f"Created: {POINTS_PATH}")

print("Next: setup_particle_sampler.py")
print('  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_particle_sampler.py", encoding="utf-8").read())')
