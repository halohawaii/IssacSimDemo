# -*- coding: utf-8 -*-
"""Add Particle Sampler on Cube Mesh -> WaterPoints. English console only.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_particle_sampler.py", encoding="utf-8").read())
"""

import omni.kit.commands
import omni.usd
from pxr import Gf, PhysxSchema, Sdf, UsdGeom

PARTICLE_SYSTEM = "/World/ParticleSystem"
POINTS_PATH = "/World/WaterPoints"
SOURCE_CUBE = "/World/Cube"
MESH_PATH = "/World/WaterSource"

stage = omni.usd.get_context().get_stage()
if stage is None:
    raise RuntimeError("No stage open")

if not stage.GetPrimAtPath(POINTS_PATH):
    raise RuntimeError(f"Missing {POINTS_PATH}. Run setup_water_points.py first.")

ps_prim = stage.GetPrimAtPath(PARTICLE_SYSTEM)
if not ps_prim or not ps_prim.IsA(PhysxSchema.PhysxParticleSystem):
    raise RuntimeError(f"Missing {PARTICLE_SYSTEM}")

ps = PhysxSchema.PhysxParticleSystem(ps_prim)
contact_offset = ps.GetParticleContactOffsetAttr().Get()
if contact_offset is None or contact_offset <= 0:
    contact_offset = 0.05

fluid_rest_offset = 0.99 * 0.6 * contact_offset
sampling_distance = 2.0 * fluid_rest_offset

mesh = UsdGeom.Mesh.Get(stage, MESH_PATH)
if not mesh:
    omni.kit.commands.execute(
        "CreateMeshPrimWithDefaultXform",
        prim_type="Cube",
        prim_path=MESH_PATH,
        u_patches=2,
        v_patches=2,
        select_new_prim=False,
        prepend_default_prim=False,
    )
    mesh = UsdGeom.Mesh.Get(stage, MESH_PATH)
    if not mesh:
        raise RuntimeError(f"Failed to create {MESH_PATH}")

    src = stage.GetPrimAtPath(SOURCE_CUBE)
    if src and src.IsA(UsdGeom.Cube):
        xform = UsdGeom.Xformable(src)
        world_xf = xform.ComputeLocalToWorldTransform(0)
        t = world_xf.ExtractTranslation()
        omni.kit.commands.execute(
            "TransformPrim",
            path=mesh.GetPath(),
            new_transform_matrix=Gf.Matrix4d().SetTranslate(Gf.Vec3d(t[0], t[1], t[2])),
        )
        UsdGeom.Imageable(src).CreateVisibilityAttr("invisible")
        print(f"Hidden {SOURCE_CUBE}; sample from {MESH_PATH}")
    else:
        omni.kit.commands.execute(
            "TransformPrim",
            path=mesh.GetPath(),
            new_transform_matrix=Gf.Matrix4d().SetTranslate(Gf.Vec3d(0, 80, 0)),
        )

mesh_prim = mesh.GetPrim()
if mesh_prim.HasAPI(PhysxSchema.PhysxParticleSamplingAPI):
    sampling = PhysxSchema.PhysxParticleSamplingAPI(mesh_prim)
    print(f"{MESH_PATH}: update Particle Sampler")
else:
    sampling = PhysxSchema.PhysxParticleSamplingAPI.Apply(mesh_prim)
    print(f"{MESH_PATH}: added Particle Sampler")

sampling.CreateParticlesRel().SetTargets([Sdf.Path(POINTS_PATH)])
sampling.CreateSamplingDistanceAttr().Set(sampling_distance)
sampling.CreateMaxSamplesAttr().Set(500000)
sampling.CreateVolumeAttr().Set(True)

print(f"  Target: {POINTS_PATH}")
print(f"  Sampling Distance: {sampling_distance:.4f}")
print("  Play and wait for sampling")
