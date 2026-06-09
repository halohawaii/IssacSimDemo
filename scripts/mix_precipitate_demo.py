# -*- coding: utf-8 -*-
"""Mix + precipitate demo — ONE script from scratch.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/mix_precipitate_demo.py", encoding="utf-8").read())
  mix_precipitate_help()
  diagnose_scene()          # check paths first
  setup_mix_precipitate()   # once: liquids + sediment
  precipitate_start()       # keep Play, then mix liquids
  precipitate_stop()

Edit PATHS below to match your USD stage.
"""

from __future__ import annotations

import omni.kit.app
import omni.kit.commands
import omni.timeline
import omni.usd
from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

# ===================== EDIT FOR YOUR SCENE =====================
PS_A = "/World/p1/ParticleSystem"
PS_B = "/World/p1_01/ParticleSystem_01"
SET_A = "/World/p1/ParticleSet"
SET_B = "/World/p1_01/ParticleSet"

SHADER_A = "/World/p1/Looks/OmniSurface_Honey1/Shader"
SHADER_B = "/World/p1_01/Looks/OmniSurface_Honey2/Shader"
MAT_A = "/World/p1/Looks/OmniSurface_Honey1"
MAT_B = "/World/p1_01/Looks/OmniSurface_Honey2"

SEDIMENT_A = "/World/p1/SedimentSet"
SEDIMENT_B = "/World/p1_01/SedimentSet"
SEDIMENT_MAT_A = "/World/p1/Looks/Sediment"
SEDIMENT_MAT_B = "/World/p1_01/Looks/Sediment"

COLOR_RED = Gf.Vec3f(0.95, 0.08, 0.06)
COLOR_BLUE = Gf.Vec3f(0.08, 0.18, 0.95)
COLOR_SUPER = Gf.Vec3f(0.72, 0.50, 0.90)

# --- sediment spawn (edit here) ---
# SEDIMENT_FIXED_LOCAL = spawn point (cm), bottom layer of grain grid
#   SEDIMENT_USE_WORLD=True  -> WORLD coords, both sets at the SAME spot (one jar mix)
#   SEDIMENT_USE_WORLD=False -> local to /World/p1 AND /World/p1_01 separately (positions WILL differ)
SEDIMENT_USE_WORLD = True
SEDIMENT_SINGLE_SET = True   # only /World/p1/SedimentSet — avoid duplicate grains (recommended)
SEDIMENT_FIXED_LOCAL = Gf.Vec3f(5.0, 5.0, 5.0)
SEDIMENT_SPAWN_MODE = "fixed"

SEDIMENT_SPACING = 0.25
SEDIMENT_GRID = (4, 4, 2)   # 32 grains, 2 layers
SEDIMENT_DENSITY = 2400.0   # must exceed liquid ~1000 to sink
GRAIN_WIDTH = 0.17          # visible grains (not tiny specks)
GRAIN_WIDTH_JITTER = 0.15
SEDIMENT_GRAVITY_SCALE = 1.5
SEDIMENT_SELF_COLLISION = False
SEDIMENT_PARTICLE_GROUP = 0  # same group as fluid — proper sink/buoyancy
SEDIMENT_PHYSICS = True
SEDIMENT_STOP_ON_ENABLE = False  # True = Stop->Play on mix; often FREEZES — keep False
SEDIMENT_COLOR = Gf.Vec3f(0.12, 0.04, 0.16)
SEDIMENT_ENABLE_VEL_Z = -1.5  # gentle downward kick when grains spawn

UPDATE_INTERVAL = 15
CONTACT_RADIUS = 6.0
SEPARATION_DIST = 12.0
REQUIRE_SEPARATION = True
MAX_SAMPLES = 16
SETUP_REQUIRE_STOP = True  # setup while Play can freeze — Stop first
# ================================================================

_subscription = None
_timeline_sub = None
_frame_counter = 0
_triggered = False
_seen_separated = False
_sediment_center = SEDIMENT_FIXED_LOCAL
_internal_timeline_pause = False
_shader_paths: tuple[str, str] | None = None


def _stop_listeners() -> None:
    global _subscription, _timeline_sub
    sub, tl = _subscription, _timeline_sub
    _subscription = None
    _timeline_sub = None
    if sub is not None:
        try:
            sub.unsubscribe()
        except Exception:
            pass
    if tl is not None:
        try:
            tl.unsubscribe()
        except Exception:
            pass


def _stage():
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")
    return stage



def _ps_target(stage, set_path: str) -> str | None:
    prim = stage.GetPrimAtPath(set_path)
    if not prim or not prim.HasAPI(PhysxSchema.PhysxParticleAPI):
        return None
    rel = PhysxSchema.PhysxParticleAPI(prim).GetParticleSystemRel().GetTargets()
    return str(rel[0]) if rel else None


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


def mix_precipitate_help() -> None:
    print(
        """
=== Mix + Precipitate (from scratch) ===

STAGE needs:
  - Two fluid ParticleSets (red + blue), each with Isosurface ON
  - Material on each ParticleSystem (not ParticleSet)
  - Optional: test tube with static collider

ORDER (every session):
  0. Stop timeline (important — setup while Play can freeze)
  1. setup_mix_precipitate()
  2. Play -> precipitate_start()
  3. Pour liquids (separate first, then mix in same jar)
  4. On contact: pale liquid + fine grains (position INSIDE liquid, not above jar)
  5. Stop timeline -> auto restore red/blue, hide sediment

  SEDIMENT_PHYSICS=False  -> color only, safest if jar gets knocked over
  SEDIMENT_FIXED_LOCAL    -> spawn point; tube collider must be Static (not dynamic)
  PBD solid grains look like small spheres — use tiny GRAIN_WIDTH for powder look

  precipitate_reset()  precipitate_force()  print_sediment_spawn_hint()
"""
    )


def diagnose_scene() -> bool:
    stage = _stage()
    playing = omni.timeline.get_timeline_interface().is_playing()
    ok = True
    print(f"=== diagnose_scene  playing={playing} ===")

    for label, path in (("PS_A", PS_A), ("PS_B", PS_B), ("SET_A", SET_A), ("SET_B", SET_B)):
        p = stage.GetPrimAtPath(path)
        if not p or not p.IsValid():
            print(f"[ERR] missing {label}: {path}")
            ok = False
        else:
            print(f"[OK] {label}: {path}")

    ta, tb = _ps_target(stage, SET_A), _ps_target(stage, SET_B)
    print(f"     SET_A -> {ta}")
    print(f"     SET_B -> {tb}")
    if ta != tb:
        print("[WARN] Two ParticleSystems — sediment created on BOTH (OK)")

    for label, ps, sh in (("A", PS_A, SHADER_A), ("B", PS_B, SHADER_B)):
        bound = _shader_from_ps(stage, ps)
        exists = stage.GetPrimAtPath(sh).IsValid()
        if not bound and not exists:
            print(f"[ERR] no shader for liquid {label} (bind material on {ps})")
            ok = False
        else:
            print(f"[OK] shader {label}: {bound or sh}")

    for label, path in (("SED_A", SEDIMENT_A), ("SED_B", SEDIMENT_B)):
        p = stage.GetPrimAtPath(path)
        if p and p.IsValid():
            en = PhysxSchema.PhysxParticleAPI(p).GetParticleEnabledAttr().Get()
            n = len(UsdGeom.Points(p).GetPointsAttr().Get() or [])
            print(f"[OK] {label}: {path}  grains={n}  enabled={en}")
        else:
            print(f"[WARN] {label} not created yet — run setup_mix_precipitate()")

    if playing:
        print("     particles: skipped while Play (avoid freeze)")
    else:
        na = _count_live_positions(stage, SET_A)
        nb = _count_live_positions(stage, SET_B)
        print(f"     particles A={na}  B={nb}")

    if not playing:
        print("[WARN] Timeline STOPPED — precipitate_start only updates while Play")
    print("=== end diagnose ===")
    return ok


def _count_live_positions(stage, set_path: str) -> int:
    prim = stage.GetPrimAtPath(set_path)
    if not prim or not prim.IsValid():
        return 0
    if prim.HasAPI(PhysxSchema.PhysxParticleSetAPI):
        sim = PhysxSchema.PhysxParticleSetAPI(prim).GetSimulationPointsAttr().Get()
        if sim is not None:
            n = len(sim)
            return min(n, 9999) if n > 5000 else n
    if prim.IsA(UsdGeom.Points):
        pos = UsdGeom.Points(prim).GetPointsAttr().Get()
        if pos:
            n = len(pos)
            return min(n, 9999) if n > 5000 else n
    return 0


def _positions_sampled(stage, set_path: str, max_n: int = MAX_SAMPLES):
    """Small sample only — never copy full simulation buffer."""
    prim = stage.GetPrimAtPath(set_path)
    if not prim or not prim.IsValid():
        return None
    pos = None
    if prim.HasAPI(PhysxSchema.PhysxParticleSetAPI):
        sim = PhysxSchema.PhysxParticleSetAPI(prim).GetSimulationPointsAttr().Get()
        if sim:
            pos = sim
    if pos is None and prim.IsA(UsdGeom.Points):
        pos = UsdGeom.Points(prim).GetPointsAttr().Get()
    if not pos:
        return None
    n = len(pos)
    if n == 0:
        return None
    if n <= max_n:
        return _subsample(pos, max_n)
    step = max(1, n // max_n)
    return [pos[i] for i in range(0, n, step)][:max_n]


def _get_positions(stage, set_path: str):
    prim = stage.GetPrimAtPath(set_path)
    if not prim or not prim.IsValid():
        return None
    if prim.HasAPI(PhysxSchema.PhysxParticleSetAPI):
        sim = PhysxSchema.PhysxParticleSetAPI(prim).GetSimulationPointsAttr().Get()
        if sim:
            return sim
    if prim.IsA(UsdGeom.Points):
        pos = UsdGeom.Points(prim).GetPointsAttr().Get()
        if pos:
            return pos
    if prim.IsA(UsdGeom.PointInstancer):
        pos = UsdGeom.PointInstancer(prim).GetPositionsAttr().Get()
        if pos:
            return pos
    return None


def _set_shader_color(shader_path: str, color: Gf.Vec3f) -> bool:
    stage = _stage()
    sh = UsdShade.Shader.Get(stage, Sdf.Path(shader_path))
    if not sh:
        return False
    for name in (
        "specular_transmission_color",
        "specular_transmission_scattering_color",
        "diffuse_reflection_color",
    ):
        inp = sh.GetInput(name)
        if inp:
            inp.Set(color)
    tw = sh.GetInput("specular_transmission_weight")
    if tw:
        tw.Set(1.0)
    sw = sh.GetInput("specular_transmission_scattering_weight")
    if sw:
        sw.Set(0.1)
    return True


def _bind_mat(ps_path: str, mat_path: str) -> None:
    omni.kit.commands.execute(
        "BindMaterialCommand",
        prim_path=ps_path,
        material_path=mat_path,
        strength=None,
    )


def _enable_isosurface(ps_path: str) -> None:
    stage = _stage()
    prim = stage.GetPrimAtPath(ps_path)
    if not prim:
        return
    if not prim.HasAPI(PhysxSchema.PhysxParticleIsosurfaceAPI):
        PhysxSchema.PhysxParticleIsosurfaceAPI.Apply(prim)
    PhysxSchema.PhysxParticleIsosurfaceAPI(prim).CreateIsosurfaceEnabledAttr().Set(True)


def _link_set(set_path: str, ps_path: str) -> None:
    stage = _stage()
    prim = stage.GetPrimAtPath(set_path)
    if not prim:
        raise RuntimeError(f"Missing {set_path}")
    PhysxSchema.PhysxParticleAPI(prim).CreateParticleSystemRel().SetTargets([ps_path])
    UsdGeom.Imageable(prim).MakeVisible()


def _centroid(positions) -> Gf.Vec3f:
    if not positions:
        return Gf.Vec3f(0, 0, 0)
    sx = sy = sz = 0.0
    for p in positions:
        sx += p[0]
        sy += p[1]
        sz += p[2]
    n = float(len(positions))
    return Gf.Vec3f(sx / n, sy / n, sz / n)


def _subsample(positions, max_n: int = MAX_SAMPLES) -> list:
    if not positions or len(positions) <= max_n:
        return list(positions) if positions else []
    step = max(1, len(positions) // max_n)
    return [positions[i] for i in range(0, len(positions), step)][:max_n]


def _world_matrix(stage, prim_path: str):
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    xf = UsdGeom.Xformable(prim)
    if not xf:
        return None
    return xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())


def _local_to_world(stage, prim_path: str, p) -> Gf.Vec3f:
    m = _world_matrix(stage, prim_path)
    if m is None:
        return Gf.Vec3f(float(p[0]), float(p[1]), float(p[2]))
    w = m.Transform(Gf.Vec3d(p[0], p[1], p[2]))
    return Gf.Vec3f(w[0], w[1], w[2])


def _world_to_local(stage, prim_path: str, p: Gf.Vec3f) -> Gf.Vec3f:
    m = _world_matrix(stage, prim_path)
    if m is None:
        return p
    l = m.GetInverse().Transform(Gf.Vec3d(p[0], p[1], p[2]))
    return Gf.Vec3f(l[0], l[1], l[2])


def _batch_local_to_world(stage, prim_path: str, positions) -> list[Gf.Vec3f]:
    m = _world_matrix(stage, prim_path)
    if m is None:
        return [Gf.Vec3f(float(p[0]), float(p[1]), float(p[2])) for p in positions]
    out = []
    for p in positions:
        w = m.Transform(Gf.Vec3d(p[0], p[1], p[2]))
        out.append(Gf.Vec3f(w[0], w[1], w[2]))
    return out


def _batch_world_to_local(stage, prim_path: str, positions) -> list[Gf.Vec3f]:
    m = _world_matrix(stage, prim_path)
    if m is None:
        return list(positions)
    inv = m.GetInverse()
    out = []
    for p in positions:
        l = inv.Transform(Gf.Vec3d(p[0], p[1], p[2]))
        out.append(Gf.Vec3f(l[0], l[1], l[2]))
    return out


def _get_world_positions(stage, set_path: str, max_samples: int | None = MAX_SAMPLES) -> list[Gf.Vec3f] | None:
    pos = _get_positions(stage, set_path)
    if not pos:
        return None
    if max_samples and len(pos) > max_samples:
        pos = _subsample(pos, max_samples)
    return _batch_local_to_world(stage, set_path, pos)


def _dist3(a: Gf.Vec3f, b: Gf.Vec3f) -> float:
    dx, dy, dz = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return (dx * dx + dy * dy + dz * dz) ** 0.5


def _contact_cluster(pos_a, pos_b, radius: float) -> list[Gf.Vec3f]:
    """World-space particles within radius of opposite liquid (subsampled)."""
    if not pos_a or not pos_b:
        return []
    sa = _subsample(pos_a, MAX_SAMPLES)
    sb = _subsample(pos_b, MAX_SAMPLES)
    r2 = radius * radius
    cluster: list[Gf.Vec3f] = []
    seen_a: set[tuple[float, float, float]] = set()
    seen_b: set[tuple[float, float, float]] = set()
    for pa in sa:
        key_a = (round(pa[0], 3), round(pa[1], 3), round(pa[2], 3))
        if key_a in seen_a:
            continue
        for pb in sb:
            dx, dy, dz = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
            if dx * dx + dy * dy + dz * dz <= r2:
                cluster.append(pa)
                seen_a.add(key_a)
                key_b = (round(pb[0], 3), round(pb[1], 3), round(pb[2], 3))
                if key_b not in seen_b:
                    cluster.append(pb)
                    seen_b.add(key_b)
                break
    return cluster


def _spawn_center_world(pos_a, pos_b, radius: float) -> Gf.Vec3f:
    """Spawn at contact overlap — NOT midpoint between two jar centroids."""
    cluster = _contact_cluster(pos_a, pos_b, radius)
    if cluster:
        c = _centroid(cluster)
        z = max(p[2] for p in cluster) + 2.0
        return Gf.Vec3f(c[0], c[1], z)

    ca, cb = _centroid(pos_a), _centroid(pos_b)
    if _dist3(ca, cb) <= radius * 2.0:
        merged = list(pos_a) + list(pos_b)
        c = _centroid(merged)
        z = max(p[2] for p in merged) + 2.0
        return Gf.Vec3f(c[0], c[1], z)

    target = pos_a if len(pos_a) >= len(pos_b) else pos_b
    c = _centroid(target)
    z = max(p[2] for p in target) + 2.0
    return Gf.Vec3f(c[0], c[1], z)


def _sediment_set_paths() -> list[str]:
    paths = [SEDIMENT_A]
    if not SEDIMENT_SINGLE_SET and PS_B != PS_A:
        paths.append(SEDIMENT_B)
    return paths


def _points_for_sediment_set(stage, set_path: str, center: Gf.Vec3f) -> list[Gf.Vec3f]:
    grid = _grid_positions_local(center)
    if SEDIMENT_USE_WORLD:
        return _batch_world_to_local(stage, set_path, grid)
    return grid


def _fixed_spawn_local() -> Gf.Vec3f:
    return Gf.Vec3f(SEDIMENT_FIXED_LOCAL[0], SEDIMENT_FIXED_LOCAL[1], SEDIMENT_FIXED_LOCAL[2])


def _resolve_sediment_center(stage, on_trigger: bool = False) -> Gf.Vec3f:
    mode = SEDIMENT_SPAWN_MODE.lower()
    if mode == "fixed":
        c = _fixed_spawn_local()
        print(f"[OK] sediment local: ({c[0]:.1f}, {c[1]:.1f}, {c[2]:.1f})")
        return c
    if mode in ("auto", "contact") and on_trigger:
        wa = _get_world_positions(stage, SET_A, MAX_SAMPLES)
        wb = _get_world_positions(stage, SET_B, MAX_SAMPLES)
        if wa and wb:
            return _spawn_center_world(wa, wb, CONTACT_RADIUS)
    if mode in ("auto", "contact"):
        return _compute_sediment_center_auto(stage)
    return _fixed_spawn_local()


def _compute_sediment_center_auto(stage) -> Gf.Vec3f:
    pos_a = _positions_sampled(stage, SET_A)
    pos_b = _positions_sampled(stage, SET_B)
    if not pos_a and not pos_b:
        print("[WARN] no liquid sample — using SEDIMENT_FIXED_LOCAL")
        return _fixed_spawn_local()
    wa = _batch_local_to_world(stage, SET_A, pos_a or [])
    wb = _batch_local_to_world(stage, SET_B, pos_b or [])
    target = wa if len(wa) >= len(wb) else wb
    if not target:
        target = wa or wb
    c = _centroid(target)
    z = max(p[2] for p in target) + 2.0
    center = Gf.Vec3f(c[0], c[1], z)
    print(f"[OK] sediment auto (world): ({center[0]:.1f}, {center[1]:.1f}, {center[2]:.1f})")
    return center


def print_sediment_spawn_hint() -> None:
    """Lightweight hint — edit SEDIMENT_FIXED_LOCAL at script top."""
    stage = _stage()
    space = "world" if SEDIMENT_USE_WORLD else "local (per p1 / p1_01)"
    print("=== sediment spawn hint ===")
    print(f"  SEDIMENT_USE_WORLD={SEDIMENT_USE_WORLD}  SEDIMENT_SINGLE_SET={SEDIMENT_SINGLE_SET}")
    print(f"  SEDIMENT_FIXED_LOCAL ({space}): ({SEDIMENT_FIXED_LOCAL[0]}, {SEDIMENT_FIXED_LOCAL[1]}, {SEDIMENT_FIXED_LOCAL[2]})")
    print(f"  active sets: {_sediment_set_paths()}")
    if SEDIMENT_USE_WORLD:
        c = _fixed_spawn_local()
        wpts = _grid_positions_local(c)
        for path in _sediment_set_paths():
            lp = _batch_world_to_local(stage, path, wpts)
            if lp:
                lc = _centroid(lp)
                print(f"  {path} local after convert: ({lc[0]:.2f}, {lc[1]:.2f}, {lc[2]:.2f})")
    if not omni.timeline.get_timeline_interface().is_playing():
        for label, sp in (("A", SET_A), ("B", SET_B)):
            pos = _positions_sampled(stage, sp, 8)
            if pos:
                c = _centroid(pos)
                zm = max(p[2] for p in pos)
                print(f"  liquid {label} sample (local): ({c[0]:.2f}, {c[1]:.2f}, {c[2]:.2f})  maxZ={zm:.2f}")
    print("=== end hint ===")


def _compute_sediment_center(stage) -> Gf.Vec3f:
    return _resolve_sediment_center(stage, on_trigger=False)


def _grid_positions_local(center: Gf.Vec3f | None = None) -> list[Gf.Vec3f]:
    c = center or _sediment_center
    nx, ny, nz = SEDIMENT_GRID
    sx, sy = (nx - 1) * SEDIMENT_SPACING, (ny - 1) * SEDIMENT_SPACING
    cx, cy, cz = c[0], c[1], c[2]
    out = []
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                out.append(
                    Gf.Vec3f(
                        cx - sx * 0.5 + ix * SEDIMENT_SPACING,
                        cy - sy * 0.5 + iy * SEDIMENT_SPACING,
                        cz + iz * SEDIMENT_SPACING,
                    )
                )
    return out


def _grain_widths(n: int) -> list[float]:
    if GRAIN_WIDTH_JITTER <= 0:
        return [GRAIN_WIDTH] * n
    out = []
    for i in range(n):
        t = (i * 7 + 3) % 10 / 10.0
        w = GRAIN_WIDTH * (1.0 - GRAIN_WIDTH_JITTER * 0.5 + GRAIN_WIDTH_JITTER * t)
        out.append(max(GRAIN_WIDTH * 0.5, w))
    return out


def _apply_sediment_local(stage, center: Gf.Vec3f) -> None:
    for path in _sediment_set_paths():
        prim = stage.GetPrimAtPath(path)
        if not prim or not prim.IsValid():
            continue
        local_pts = _points_for_sediment_set(stage, path, center)
        pts = UsdGeom.Points(prim)
        pts.GetPointsAttr().Set(local_pts)
        pts.GetWidthsAttr().Set(_grain_widths(len(local_pts)))


def _ensure_sediment_material(stage, mat_path: str) -> None:
    looks = mat_path.rsplit("/", 1)[0]
    if not stage.GetPrimAtPath(looks).IsValid():
        stage.DefinePrim(Sdf.Path(looks), "Scope")
    if stage.GetPrimAtPath(mat_path).IsValid():
        mat = stage.GetPrimAtPath(mat_path)
        omni.usd.create_material_input(mat, "diffuse_color_constant", SEDIMENT_COLOR, Sdf.ValueTypeNames.Color3f)
        omni.usd.create_material_input(mat, "reflection_roughness_constant", 0.92, Sdf.ValueTypeNames.Float)
        omni.usd.create_material_input(mat, "metallic_constant", 0.0, Sdf.ValueTypeNames.Float)
        _apply_sediment_pbd(mat)
        return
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
    if src != mat_path:
        omni.kit.commands.execute("MovePrims", paths_to_move={src: mat_path})
    mat = stage.GetPrimAtPath(mat_path)
    omni.usd.create_material_input(mat, "diffuse_color_constant", SEDIMENT_COLOR, Sdf.ValueTypeNames.Color3f)
    omni.usd.create_material_input(mat, "reflection_roughness_constant", 0.92, Sdf.ValueTypeNames.Float)
    omni.usd.create_material_input(mat, "metallic_constant", 0.0, Sdf.ValueTypeNames.Float)
    _apply_sediment_pbd(mat)


def _apply_sediment_pbd(mat_prim) -> None:
    """PBD physics on sediment material — gravity + heavy solid."""
    pbd = PhysxSchema.PhysxPBDMaterialAPI.Apply(mat_prim)
    pbd.CreateGravityScaleAttr().Set(SEDIMENT_GRAVITY_SCALE)
    pbd.CreateFrictionAttr().Set(0.5)
    pbd.CreateViscosityAttr().Set(0.0)
    pbd.CreateCohesionAttr().Set(0.0)
    pbd.CreateDensityAttr().Set(SEDIMENT_DENSITY)


def _configure_sediment_physics(prim, ps_path: str) -> None:
    PhysxSchema.PhysxParticleSetAPI.Apply(prim).CreateFluidAttr(False)
    api = PhysxSchema.PhysxParticleAPI.Apply(prim)
    if not api.GetParticleSystemRel().GetTargets():
        api.CreateParticleSystemRel().SetTargets([ps_path])
    api.CreateSelfCollisionAttr().Set(SEDIMENT_SELF_COLLISION)
    api.CreateParticleGroupAttr().Set(SEDIMENT_PARTICLE_GROUP)
    api.CreateParticleEnabledAttr().Set(False)
    UsdPhysics.MassAPI.Apply(prim).CreateDensityAttr().Set(SEDIMENT_DENSITY)


def _ensure_sediment_set(stage, set_path: str, ps_path: str, mat_path: str, center: Gf.Vec3f) -> None:
    local_pts = _points_for_sediment_set(stage, set_path, center)
    n = len(local_pts)
    widths = _grain_widths(n)
    prim = stage.GetPrimAtPath(set_path)
    if prim and prim.IsValid():
        pts = UsdGeom.Points(prim)
        pts.GetPointsAttr().Set(local_pts)
        pts.GetWidthsAttr().Set(widths)
    else:
        pts = UsdGeom.Points.Define(stage, set_path)
        pts.GetPointsAttr().Set(local_pts)
        pts.GetWidthsAttr().Set(widths)
        prim = pts.GetPrim()

    _configure_sediment_physics(prim, ps_path)
    UsdGeom.Imageable(prim).MakeInvisible()

    _ensure_sediment_material(stage, mat_path)
    omni.kit.commands.execute(
        "BindMaterialCommand",
        prim_path=set_path,
        material_path=mat_path,
        strength=UsdShade.Tokens.strongerThanDescendants,
    )
    try:
        from omni.physx.scripts import physicsUtils

        physicsUtils.add_physics_material_to_prim(stage, prim, mat_path)
    except ImportError:
        pass
    print(f"[OK] sediment {n} grains  density={SEDIMENT_DENSITY}  width~{GRAIN_WIDTH} -> {set_path}")


def setup_mix_precipitate() -> None:
    """Configure liquids (red/blue) + hidden sediment grains. Run while STOPPED."""
    global _sediment_center, _triggered, _seen_separated
    if SETUP_REQUIRE_STOP and omni.timeline.get_timeline_interface().is_playing():
        print("[ERR] Stop timeline first, then setup_mix_precipitate()")
        print("      setup while Play can freeze Isaac Sim (physics rebuild)")
        return

    stage = _stage()
    print("=== setup_mix_precipitate ===")

    print("[1/3] liquids...")
    _link_set(SET_A, PS_A)
    _link_set(SET_B, PS_B)
    _enable_isosurface(PS_A)
    _enable_isosurface(PS_B)
    _bind_mat(PS_A, MAT_A)
    _bind_mat(PS_B, MAT_B)
    _set_shader_color(SHADER_A, COLOR_RED)
    _set_shader_color(SHADER_B, COLOR_BLUE)

    print(f"[2/3] sediment local={SEDIMENT_FIXED_LOCAL}...")
    _sediment_center = _compute_sediment_center(stage)

    print("[3/3] sediment sets...")
    _ensure_sediment_set(stage, SEDIMENT_A, PS_A, SEDIMENT_MAT_A, _sediment_center)
    if not SEDIMENT_SINGLE_SET and PS_B != PS_A:
        _ensure_sediment_set(stage, SEDIMENT_B, PS_B, SEDIMENT_MAT_B, _sediment_center)

    _triggered = False
    _seen_separated = False
    print("Done. Play -> precipitate_start() -> mix liquids.")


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


def _has_contact(pos_a, pos_b, radius: float) -> bool:
    if not pos_a or not pos_b:
        return False
    sa = pos_a if len(pos_a) <= MAX_SAMPLES else [pos_a[i] for i in range(0, len(pos_a), max(1, len(pos_a) // MAX_SAMPLES))][:MAX_SAMPLES]
    sb = pos_b if len(pos_b) <= MAX_SAMPLES else [pos_b[i] for i in range(0, len(pos_b), max(1, len(pos_b) // MAX_SAMPLES))][:MAX_SAMPLES]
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


def _enable_sediment(stage, path: str) -> None:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return
    if prim.HasAPI(PhysxSchema.PhysxParticleAPI):
        PhysxSchema.PhysxParticleAPI(prim).CreateParticleEnabledAttr().Set(True)
    if prim.IsA(UsdGeom.Points) and SEDIMENT_ENABLE_VEL_Z != 0.0:
        pts = UsdGeom.Points(prim)
        n = len(pts.GetPointsAttr().Get() or [])
        if n:
            pts.GetVelocitiesAttr().Set([Gf.Vec3f(0.0, 0.0, SEDIMENT_ENABLE_VEL_Z)] * n)
    UsdGeom.Imageable(prim).MakeVisible()


def _disable_sediment(stage, path: str) -> None:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        return
    if prim.HasAPI(PhysxSchema.PhysxParticleAPI):
        PhysxSchema.PhysxParticleAPI(prim).CreateParticleEnabledAttr().Set(False)
    UsdGeom.Imageable(prim).MakeInvisible()


def _relocate_sediment(stage, _pos_a=None, _pos_b=None) -> Gf.Vec3f:
    if SEDIMENT_SPAWN_MODE.lower() == "fixed":
        center = _fixed_spawn_local()
    else:
        center = _resolve_sediment_center(stage, on_trigger=True)
    _apply_sediment_local(stage, center)
    space = "world" if SEDIMENT_USE_WORLD else "local"
    print(f"[OK] sediment {space}: ({center[0]:.1f},{center[1]:.1f},{center[2]:.1f})  sets={_sediment_set_paths()}")
    return center


def _activate_sediment_physics(stage) -> None:
    """Enable sediment at mix contact. Avoid Stop->Play — that rebuilds PhysX and often freezes."""
    global _internal_timeline_pause
    tl = omni.timeline.get_timeline_interface()
    was_playing = tl.is_playing()

    if SEDIMENT_STOP_ON_ENABLE and was_playing:
        _internal_timeline_pause = True
        tl.stop()

    _relocate_sediment(stage)
    for path in _sediment_set_paths():
        _enable_sediment(stage, path)

    if SEDIMENT_STOP_ON_ENABLE and was_playing:
        _internal_timeline_pause = False
        tl.play()
        print("[OK] sediment enabled (Stop->Play — may stutter)")
    elif was_playing:
        print("[OK] sediment enabled in-place while Play")
    else:
        print("[OK] sediment enabled — press Play to simulate")


def _trigger_precipitation(stage) -> None:
    global _triggered
    if _triggered:
        return
    _triggered = True

    sa, sb = _resolve_shaders(stage)
    ok_a = _set_shader_color(sa, COLOR_SUPER)
    ok_b = _set_shader_color(sb, COLOR_SUPER)

    if SEDIMENT_PHYSICS:
        _activate_sediment_physics(stage)
        print(f"[OK] PRECIPITATION  color + {len(_sediment_set_paths())} grain set(s)")
    else:
        print(f"[OK] PRECIPITATION  color only (SEDIMENT_PHYSICS=False)  shaderA={ok_a}  shaderB={ok_b}")


def precipitate_update() -> bool:
    global _seen_separated
    if _triggered:
        return True
    stage = _stage()
    pos_a = _positions_sampled(stage, SET_A)
    pos_b = _positions_sampled(stage, SET_B)
    if not pos_a or not pos_b:
        return False

    ca, cb = _centroid(pos_a), _centroid(pos_b)
    dist = _dist3(ca, cb)

    if REQUIRE_SEPARATION:
        if dist >= SEPARATION_DIST:
            _seen_separated = True
            return False
        if not _seen_separated:
            return False

    if _has_contact(pos_a, pos_b, CONTACT_RADIUS):
        _trigger_precipitation(stage)
        return True
    return False



def precipitate_reset() -> None:
    """Restore red/blue liquids and hide sediment."""
    global _triggered, _seen_separated, _shader_paths, _internal_timeline_pause, _frame_counter
    stage = _stage()
    _shader_paths = None
    _internal_timeline_pause = False
    _frame_counter = 0
    sa, sb = _resolve_shaders(stage)
    _set_shader_color(sa, COLOR_RED)
    _set_shader_color(sb, COLOR_BLUE)
    _disable_sediment(stage, SEDIMENT_A)
    if not SEDIMENT_SINGLE_SET and PS_B != PS_A:
        _disable_sediment(stage, SEDIMENT_B)
    _triggered = False
    _seen_separated = False
    print("[OK] reset: red/blue restored, sediment hidden")


def _on_timeline_stop(_event) -> None:
    if _internal_timeline_pause:
        return
    precipitate_reset()


def _on_update(_event) -> None:
    global _frame_counter
    if not omni.timeline.get_timeline_interface().is_playing():
        return
    _frame_counter += 1
    if _frame_counter % UPDATE_INTERVAL != 0:
        return
    precipitate_update()


def precipitate_start() -> None:
    global _subscription, _timeline_sub, _frame_counter, _triggered, _seen_separated, _shader_paths
    _stop_listeners()
    _frame_counter = 0
    _triggered = False
    _seen_separated = not REQUIRE_SEPARATION
    _shader_paths = None

    if not diagnose_scene():
        print("[WARN] fix [ERR] above before expecting results")

    _subscription = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
        _on_update, name="mix_precipitate"
    )
    _timeline_sub = omni.timeline.get_timeline_interface().get_timeline_event_stream().create_subscription_to_pop_by_type(
        int(omni.timeline.TimelineEventType.STOP),
        _on_timeline_stop,
    )

    print("precipitate_start: waiting for mix")
    print(f"  sediment at SEDIMENT_FIXED_LOCAL  separation>={SEPARATION_DIST}")
    if not omni.timeline.get_timeline_interface().is_playing():
        print("[WARN] Press Play")


def precipitate_stop() -> None:
    global _shader_paths, _triggered, _seen_separated
    _stop_listeners()
    _shader_paths = None
    precipitate_reset()
    print("precipitate stopped")


def precipitate_force() -> None:
    """Test color + sediment at SEDIMENT_FIXED_LOCAL."""
    stage = _stage()
    _resolve_shaders(stage)
    _trigger_precipitation(stage)


def precipitate_bootstrap() -> None:
    """One-shot: Stop -> reset -> setup -> start. Paste-friendly entry for Script Editor."""
    tl = omni.timeline.get_timeline_interface()
    if tl.is_playing():
        tl.stop()
        print("[OK] auto-stopped timeline (setup must run while Stop)")
    precipitate_reset()
    setup_mix_precipitate()
    precipitate_start()
    print("Now press Play, then pull dividers apart and mix liquids.")
