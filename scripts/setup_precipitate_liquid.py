# -*- coding: utf-8 -*-
"""Setup sediment (precipitate) particle set for mix demo.

Requires: two fluid ParticleSets + one ParticleSystem (can share PS with liquids).
Run once in your new USD scene after liquids exist.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_precipitate_liquid.py", encoding="utf-8").read())
  precipitate_help()
  setup_precipitate_liquid()
"""

from __future__ import annotations

import omni.kit.commands
import omni.usd
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdPhysics, UsdShade

# --- edit for your new USD scene ---
PARTICLE_SYSTEM = "/World/p1/ParticleSystem"
SEDIMENT_SET = "/World/p1/SedimentSet"
SEDIMENT_MAT = "/World/p1/Looks/Sediment"

# spawn box for solid grains (cm, stage units) — center of test tube lower half
SEDIMENT_CENTER = Gf.Vec3f(0.0, 0.0, 4.0)
SEDIMENT_SPACING = 0.35
SEDIMENT_GRID = (8, 8, 6)  # nx, ny, nz

SEDIMENT_DENSITY = 2500.0
GRAIN_WIDTH = 0.25
SEDIMENT_COLOR = Gf.Vec3f(0.35, 0.12, 0.45)


def precipitate_help() -> None:
    print(
        """
=== Precipitate (sediment) setup ===
1. New scene: two fluid sets (red/blue) + shared ParticleSystem + Isosurface ON
2. Edit paths at top of setup_precipitate_liquid.py
3. setup_precipitate_liquid()
4. liquid_precipitate_mix.py -> precipitate_start()

Effect: on mix contact -> enable solid grains (sink & pile) + pale supernatant liquid
SedimentSet uses fluid=OFF, no isosurface — visible as dark grains/points.
"""
    )


def _stage():
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")
    return stage


def _grid_positions() -> list[Gf.Vec3f]:
    nx, ny, nz = SEDIMENT_GRID
    sx = (nx - 1) * SEDIMENT_SPACING
    sy = (ny - 1) * SEDIMENT_SPACING
    sz = (nz - 1) * SEDIMENT_SPACING
    cx, cy, cz = SEDIMENT_CENTER[0], SEDIMENT_CENTER[1], SEDIMENT_CENTER[2]
    out = []
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                out.append(
                    Gf.Vec3f(
                        cx - sx * 0.5 + ix * SEDIMENT_SPACING,
                        cy - sy * 0.5 + iy * SEDIMENT_SPACING,
                        cz - sz * 0.5 + iz * SEDIMENT_SPACING,
                    )
                )
    return out


def _create_sediment_material(stage) -> None:
    looks = SEDIMENT_MAT.rsplit("/", 1)[0]
    if not stage.GetPrimAtPath(looks).IsValid():
        stage.DefinePrim(Sdf.Path(looks), "Scope")
    if stage.GetPrimAtPath(SEDIMENT_MAT).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[SEDIMENT_MAT])

    created: list[str] = []
    omni.kit.commands.execute(
        "CreateAndBindMdlMaterialFromLibrary",
        mdl_name="OmniPBR.mdl",
        mtl_name="OmniPBR",
        mtl_created_list=created,
        bind_selected_prims=False,
        select_new_prim=False,
    )
    src = created[0]
    if src != SEDIMENT_MAT:
        omni.kit.commands.execute("MovePrims", paths_to_move={src: SEDIMENT_MAT})

    mat = stage.GetPrimAtPath(SEDIMENT_MAT)
    omni.usd.create_material_input(mat, "diffuse_color_constant", SEDIMENT_COLOR, Sdf.ValueTypeNames.Color3f)
    print(f"[OK] sediment material: {SEDIMENT_MAT}")


def setup_precipitate_liquid() -> None:
    stage = _stage()
    ps = stage.GetPrimAtPath(PARTICLE_SYSTEM)
    if not ps or not ps.IsA(PhysxSchema.PhysxParticleSystem):
        raise RuntimeError(f"Missing ParticleSystem: {PARTICLE_SYSTEM}")

    positions = _grid_positions()
    n = len(positions)

    if stage.GetPrimAtPath(SEDIMENT_SET).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[SEDIMENT_SET])

    pts = UsdGeom.Points.Define(stage, SEDIMENT_SET)
    pts.GetPointsAttr().Set(positions)
    pts.GetWidthsAttr().Set([GRAIN_WIDTH] * n)

    prim = pts.GetPrim()
    PhysxSchema.PhysxParticleSetAPI.Apply(prim).CreateFluidAttr(False)
    papi = PhysxSchema.PhysxParticleAPI.Apply(prim)
    papi.CreateParticleSystemRel().SetTargets([PARTICLE_SYSTEM])
    papi.CreateParticleGroupAttr().Set(0)
    papi.CreateSelfCollisionAttr().Set(True)
    papi.CreateParticleEnabledAttr().Set(False)

    mass = UsdPhysics.MassAPI.Apply(prim)
    mass.CreateDensityAttr().Set(SEDIMENT_DENSITY)

    UsdGeom.Imageable(prim).MakeInvisible()

    _create_sediment_material(stage)
    omni.kit.commands.execute(
        "BindMaterialCommand",
        prim_path=SEDIMENT_SET,
        material_path=SEDIMENT_MAT.rsplit("/", 1)[0],
        strength=UsdShade.Tokens.strongerThanDescendants,
    )

    print(f"[OK] SedimentSet: {n} grains, fluid=OFF, density={SEDIMENT_DENSITY}")
    print("     particleEnabled=False until precipitate_start() detects mix")
    print("Stop -> Play after setup.")
