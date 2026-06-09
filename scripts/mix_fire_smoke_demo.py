# -*- coding: utf-8 -*-
"""Mix contact -> purple + fire glow + rising smoke (no sediment).

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/mix_fire_smoke_demo.py", encoding="utf-8").read())
  mix_fx_help()
  setup_mix_fire_smoke()   # Stop first
  mix_fx_start()           # Play, then mix liquids
  mix_fx_stop()

Edit paths and FX_FIXED_LOCAL at script top.
"""

from __future__ import annotations

import math

import omni.kit.app
import omni.kit.commands
import omni.timeline
import omni.usd
from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdLux, UsdShade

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

FX_ROOT = "/World/p1/MixFx"
FX_LIGHT_RECT = "/World/p1/MixFx/FireRect"
FX_EMBER_ROOT = "/World/p1/MixFx/Embers"
FX_SMOKE_ROOT = "/World/p1/MixFx/Smoke"
SMOKE_MAT = "/World/p1/Looks/SmokeMat"
EMBER_MAT = "/World/p1/Looks/EmberMat"

# Spawn FX here (world cm if FX_USE_WORLD else local to FX_ROOT parent)
FX_USE_WORLD = True
FX_FIXED_LOCAL = Gf.Vec3f(5.0, 0.0, 5.0)

COLOR_RED = Gf.Vec3f(0.95, 0.08, 0.06)
COLOR_BLUE = Gf.Vec3f(0.08, 0.18, 0.95)
COLOR_MIX = Gf.Vec3f(0.55, 0.12, 0.65)

FIRE_COLOR_GLOW = Gf.Vec3f(1.0, 0.5, 0.1)
FIRE_INTENSITY = 900000.0
FIRE_FLICKER = 0.9
FIRE_RECT_SIZE = 3.5
FIRE_EXPOSURE = 7.5

EMBER_COUNT = 28
EMBER_RADIUS = 0.52
EMBER_SPREAD = 1.25
EMBER_PULSE = 1.2

SMOKE_COUNT = 40
SMOKE_SPREAD = 1.6
SMOKE_RADIUS_BASE = 0.65
SMOKE_RADIUS_TOP = 1.2
SMOKE_HEIGHT = 9.0
SMOKE_DRIFT = 0.1
SMOKE_RISE_SPEED = 0.38
SMOKE_STAGGER = 0.09
FX_ANIM_SPEED = 0.32

UPDATE_INTERVAL = 8
CONTACT_RADIUS = 6.0
SEPARATION_DIST = 12.0
REQUIRE_SEPARATION = True
MAX_SAMPLES = 16
# ================================================================

_subscription = None
_timeline_sub = None
_frame_counter = 0
_triggered = False
_seen_separated = False
_fx_active = False
_shader_paths: tuple[str, str] | None = None
_smoke_base_local: list[Gf.Vec3f] = []
_ember_base_local: list[Gf.Vec3f] = []
_ember_sphere_paths: list[str] = []
_smoke_sphere_paths: list[str] = []
_fx_phase = 0.0


def _stage():
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")
    return stage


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


def mix_fx_help() -> None:
    print(
        """
=== Mix + Fire / Smoke ===

  1. Stop -> setup_mix_fire_smoke()
  2. Play -> mix_fx_start()
  3. Separate liquids, then mix in same jar
  4. On contact: purple + orange glow + smoke

  mix_fx_force()   test FX without waiting for mix
  mix_fx_reset()   manual restore
  mix_fx_bootstrap()   Stop -> reset -> setup -> start (Script Editor)
  Edit FX_FIXED_LOCAL — place at mixed liquid surface
"""
    )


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
    return _shader_paths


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


def _world_matrix(stage, prim_path: str):
    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    xf = UsdGeom.Xformable(prim)
    if not xf:
        return None
    return xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())


def _fx_parent_path() -> str:
    return FX_ROOT.rsplit("/", 1)[0]


def _local_to_world(stage, prim_path: str, p: Gf.Vec3f) -> Gf.Vec3f:
    m = _world_matrix(stage, prim_path)
    if m is None:
        return p
    w = m.Transform(Gf.Vec3d(p[0], p[1], p[2]))
    return Gf.Vec3f(w[0], w[1], w[2])


def _world_to_local(stage, prim_path: str, p: Gf.Vec3f) -> Gf.Vec3f:
    m = _world_matrix(stage, prim_path)
    if m is None:
        return p
    l = m.GetInverse().Transform(Gf.Vec3d(p[0], p[1], p[2]))
    return Gf.Vec3f(l[0], l[1], l[2])


def _world_up(stage) -> Gf.Vec3f:
    """Stage up axis — Y-up stages must NOT rise on world Z."""
    up = UsdGeom.GetStageUpAxis(stage)
    if up == UsdGeom.Tokens.y:
        return Gf.Vec3f(0.0, 1.0, 0.0)
    return Gf.Vec3f(0.0, 0.0, 1.0)


def _horiz_basis(up: Gf.Vec3f) -> tuple[Gf.Vec3f, Gf.Vec3f]:
    """Two unit vectors perpendicular to up (smoke spreads in this plane)."""
    ref = Gf.Vec3f(0.0, 0.0, 1.0) if abs(up[1]) > 0.9 else Gf.Vec3f(0.0, 1.0, 0.0)
    u = Gf.Cross(up, ref)
    ln = u.GetLength()
    if ln < 1e-6:
        ref = Gf.Vec3f(1.0, 0.0, 0.0)
        u = Gf.Cross(up, ref)
        ln = u.GetLength()
    u = u / ln
    v = Gf.Cross(up, u)
    vl = v.GetLength()
    if vl > 1e-6:
        v = v / vl
    return u, v


def _vec_add(a: Gf.Vec3f, b: Gf.Vec3f) -> Gf.Vec3f:
    return Gf.Vec3f(a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _vec_scale(v: Gf.Vec3f, s: float) -> Gf.Vec3f:
    return Gf.Vec3f(v[0] * s, v[1] * s, v[2] * s)


def _horiz_offset(base: Gf.Vec3f, origin: Gf.Vec3f, hu: Gf.Vec3f, hv: Gf.Vec3f) -> tuple[float, float]:
    dx, dy, dz = base[0] - origin[0], base[1] - origin[1], base[2] - origin[2]
    du = dx * hu[0] + dy * hu[1] + dz * hu[2]
    dv = dx * hv[0] + dy * hv[1] + dz * hv[2]
    return du, dv


def _fx_anchor_local(stage) -> Gf.Vec3f:
    if not FX_USE_WORLD:
        return Gf.Vec3f(FX_FIXED_LOCAL[0], FX_FIXED_LOCAL[1], FX_FIXED_LOCAL[2])
    parent = FX_ROOT.rsplit("/", 1)[0]
    m = _world_matrix(stage, parent)
    if m is None:
        return Gf.Vec3f(FX_FIXED_LOCAL[0], FX_FIXED_LOCAL[1], FX_FIXED_LOCAL[2])
    l = m.GetInverse().Transform(Gf.Vec3d(FX_FIXED_LOCAL[0], FX_FIXED_LOCAL[1], FX_FIXED_LOCAL[2]))
    return Gf.Vec3f(l[0], l[1], l[2])


def _smoke_layout(stage, center: Gf.Vec3f) -> list[Gf.Vec3f]:
    """Disk in plane perpendicular to stage up."""
    up = _world_up(stage)
    hu, hv = _horiz_basis(up)
    pts = []
    golden = 2.399963229728653
    for i in range(SMOKE_COUNT):
        t = i / max(SMOKE_COUNT - 1, 1)
        r = (SMOKE_SPREAD * 0.5) * (t**0.55)
        a = i * golden
        offset = _vec_add(_vec_scale(hu, r * math.cos(a)), _vec_scale(hv, r * math.sin(a)))
        jitter = _vec_scale(up, (i % 5) * 0.08)
        pts.append(_vec_add(_vec_add(center, offset), jitter))
    return pts


def _ember_layout(stage, center: Gf.Vec3f) -> list[Gf.Vec3f]:
    up = _world_up(stage)
    hu, hv = _horiz_basis(up)
    pts = []
    for i in range(EMBER_COUNT):
        a, b = i * 2.399, i * 1.618
        r = EMBER_SPREAD * (0.2 + 0.95 * (i / max(EMBER_COUNT - 1, 1)))
        offset = _vec_add(
            _vec_add(_vec_scale(hu, r * math.cos(a)), _vec_scale(hv, r * math.sin(a))),
            _vec_scale(up, 0.35 * (0.35 + 0.65 * abs(math.sin(b)))),
        )
        pts.append(_vec_add(center, offset))
    return pts


def _ensure_mdl_material(stage, mat_path: str, mdl_name: str, mtl_name: str, inputs: dict) -> None:
    looks = mat_path.rsplit("/", 1)[0]
    if not stage.GetPrimAtPath(looks).IsValid():
        stage.DefinePrim(Sdf.Path(looks), "Scope")
    if not stage.GetPrimAtPath(mat_path).IsValid():
        created: list[str] = []
        omni.kit.commands.execute(
            "CreateAndBindMdlMaterialFromLibrary",
            mdl_name=mdl_name,
            mtl_name=mtl_name,
            mtl_created_list=created,
            bind_selected_prims=False,
            select_new_prim=False,
        )
        src = created[0]
        if src != mat_path:
            omni.kit.commands.execute("MovePrims", paths_to_move={src: mat_path})
    mat = stage.GetPrimAtPath(mat_path)
    for name, (value, typ) in inputs.items():
        omni.usd.create_material_input(mat, name, value, typ)


def _rebuild_smoke_bases(stage) -> None:
    """Bases must come from anchor layout — never from animated sphere transforms."""
    global _smoke_base_local
    _smoke_base_local = _smoke_layout(stage, _fx_anchor_local(stage))


def _ensure_smoke_material(stage) -> None:
    if stage.GetPrimAtPath(SMOKE_MAT).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[SMOKE_MAT])
    _ensure_mdl_material(
        stage,
        SMOKE_MAT,
        "OmniPBR.mdl",
        "OmniPBR",
        {
            "diffuse_color_constant": (Gf.Vec3f(0.62, 0.64, 0.66), Sdf.ValueTypeNames.Color3f),
            "reflection_roughness_constant": (1.0, Sdf.ValueTypeNames.Float),
            "metallic_constant": (0.0, Sdf.ValueTypeNames.Float),
            "enable_opacity": (False, Sdf.ValueTypeNames.Bool),
            "enable_emissive": (True, Sdf.ValueTypeNames.Bool),
            "emissive_color": (Gf.Vec3f(0.72, 0.74, 0.76), Sdf.ValueTypeNames.Color3f),
            "emissive_intensity": (95000.0, Sdf.ValueTypeNames.Float),
        },
    )


def _ensure_ember_material(stage) -> None:
    _ensure_mdl_material(
        stage,
        EMBER_MAT,
        "OmniPBR.mdl",
        "OmniPBR",
        {
            "diffuse_color_constant": (Gf.Vec3f(0.25, 0.08, 0.01), Sdf.ValueTypeNames.Color3f),
            "reflection_roughness_constant": (0.8, Sdf.ValueTypeNames.Float),
            "metallic_constant": (0.0, Sdf.ValueTypeNames.Float),
            "enable_emissive": (True, Sdf.ValueTypeNames.Bool),
            "emissive_color": (Gf.Vec3f(1.0, 0.48, 0.06), Sdf.ValueTypeNames.Color3f),
            "emissive_intensity": (220000.0, Sdf.ValueTypeNames.Float),
        },
    )


def _bind_material(stage, prim_path: str, mat_path: str) -> None:
    prim = stage.GetPrimAtPath(prim_path)
    mat = UsdShade.Material.Get(stage, mat_path)
    if prim and prim.IsValid() and mat:
        UsdShade.MaterialBindingAPI(prim).Bind(mat, UsdShade.Tokens.strongerThanDescendants)
    omni.kit.commands.execute(
        "BindMaterialCommand",
        prim_path=prim_path,
        material_path=mat_path,
        strength=UsdShade.Tokens.strongerThanDescendants,
    )


def _define_rect_fire_light(stage, anchor: Gf.Vec3f) -> UsdLux.RectLight:
    """RectLight — illuminates scene without SphereLight ball mesh."""
    up = _world_up(stage)
    if stage.GetPrimAtPath(FX_LIGHT_RECT).IsValid():
        light = UsdLux.RectLight.Get(stage, FX_LIGHT_RECT)
    else:
        light = UsdLux.RectLight.Define(stage, FX_LIGHT_RECT)
    light.CreateIntensityAttr().Set(0.0)
    light.CreateColorAttr(FIRE_COLOR_GLOW)
    light.CreateExposureAttr().Set(FIRE_EXPOSURE)
    light.CreateWidthAttr(FIRE_RECT_SIZE)
    light.CreateHeightAttr(FIRE_RECT_SIZE)
    xf = UsdGeom.Xformable(light)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp().Set(anchor)
    # USD RectLight emits along local -Z; rotate so it shines along stage up.
    if up[1] > 0.5:
        xf.AddRotateXYZOp().Set(Gf.Vec3f(-90.0, 0.0, 0.0))
    elif up[2] > 0.5:
        pass
    else:
        xf.AddRotateXYZOp().Set(Gf.Vec3f(0.0, 90.0, 0.0))
    UsdGeom.Imageable(light.GetPrim()).MakeInvisible()
    return light


def _ensure_smoke_spheres(stage, anchor: Gf.Vec3f) -> list[str]:
    """Semi-transparent glass spheres — Points always render black in RTX."""
    global _smoke_sphere_paths, _smoke_base_local
    if stage.GetPrimAtPath(FX_SMOKE_ROOT).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[FX_SMOKE_ROOT])
    stage.DefinePrim(Sdf.Path(FX_SMOKE_ROOT), "Xform")
    _smoke_base_local = _smoke_layout(stage, anchor)
    paths: list[str] = []
    for i, pos in enumerate(_smoke_base_local):
        spath = f"{FX_SMOKE_ROOT}/S{i:02d}"
        paths.append(spath)
        sph = UsdGeom.Sphere.Define(stage, spath)
        sph.CreateRadiusAttr(SMOKE_RADIUS_BASE)
        xf = UsdGeom.Xformable(sph)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp().Set(pos)
        _bind_material(stage, spath, SMOKE_MAT)
        UsdGeom.Imageable(sph.GetPrim()).MakeInvisible()
    _smoke_sphere_paths = paths
    return paths


def _sync_fx_path_cache(stage) -> None:
    """Re-exec script clears Python lists; rebuild paths from stage (not animated poses)."""
    global _ember_sphere_paths, _smoke_sphere_paths, _ember_base_local
    ember_root = stage.GetPrimAtPath(FX_EMBER_ROOT)
    if ember_root and ember_root.IsValid():
        _ember_sphere_paths = sorted(
            str(p.GetPath()) for p in ember_root.GetChildren() if p.IsA(UsdGeom.Sphere)
        )
        if not _ember_base_local:
            anchor = _fx_anchor_local(stage)
            _ember_base_local = _ember_layout(stage, anchor)
    smoke_root = stage.GetPrimAtPath(FX_SMOKE_ROOT)
    if smoke_root and smoke_root.IsValid():
        _smoke_sphere_paths = sorted(
            str(p.GetPath()) for p in smoke_root.GetChildren() if p.IsA(UsdGeom.Sphere)
        )
    if not _smoke_base_local:
        _rebuild_smoke_bases(stage)


def _set_smoke_visible(stage, on: bool) -> None:
    root = stage.GetPrimAtPath(FX_SMOKE_ROOT)
    if root and root.IsValid():
        UsdGeom.Imageable(root).MakeVisible() if on else UsdGeom.Imageable(root).MakeInvisible()
    for spath in _smoke_sphere_paths:
        prim = stage.GetPrimAtPath(spath)
        if prim and prim.IsValid():
            UsdGeom.Imageable(prim).MakeVisible() if on else UsdGeom.Imageable(prim).MakeInvisible()


def _update_smoke_spheres(stage) -> None:
    if not _smoke_sphere_paths:
        _sync_fx_path_cache(stage)
    if not _smoke_base_local:
        _rebuild_smoke_bases(stage)
    if not _smoke_sphere_paths or not _smoke_base_local:
        print("[WARN] smoke spheres missing — run setup_mix_fire_smoke()")
        return

    up = _world_up(stage)
    hu, hv = _horiz_basis(up)
    origin = _smoke_base_local[0]
    _set_smoke_visible(stage, True)
    for i, spath in enumerate(_smoke_sphere_paths):
        if i >= len(_smoke_base_local):
            break
        sph = UsdGeom.Sphere.Get(stage, spath)
        if not sph:
            continue
        pos, radius = _smoke_particle_pose(i, _smoke_base_local[i], origin, up, hu, hv)
        xf = UsdGeom.Xformable(sph)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp().Set(pos)
        sph.GetRadiusAttr().Set(radius)


def _smoke_particle_pose(
    i: int,
    base: Gf.Vec3f,
    origin: Gf.Vec3f,
    up: Gf.Vec3f,
    hu: Gf.Vec3f,
    hv: Gf.Vec3f,
) -> tuple[Gf.Vec3f, float]:
    """Same local space as ember spheres — no world round-trip."""
    life = _fx_phase * SMOKE_RISE_SPEED + i * SMOKE_STAGGER
    t = life - math.floor(life)
    if t < 0.08:
        fade = 0.5 + 0.5 * (t / 0.08)
    elif t > 0.88:
        fade = max(0.35, (1.0 - t) / 0.12)
    else:
        fade = 1.0

    du, dv = _horiz_offset(base, origin, hu, hv)
    spread_len = (du * du + dv * dv) ** 0.5
    angle = math.atan2(dv, du)
    spread = spread_len * (1.0 + 0.15 * t)
    drift = SMOKE_DRIFT * math.sin(_fx_phase * 2.1 + i * 0.5)

    rise = _vec_scale(up, t * SMOKE_HEIGHT)
    spread_off = _vec_add(
        _vec_add(_vec_scale(hu, spread * math.cos(angle)), _vec_scale(hv, spread * math.sin(angle))),
        _vec_add(_vec_scale(hu, drift), _vec_scale(hv, drift * 0.6)),
    )
    pos = _vec_add(_vec_add(base, rise), spread_off)
    radius = (SMOKE_RADIUS_BASE + t * (SMOKE_RADIUS_TOP - SMOKE_RADIUS_BASE)) * fade
    return pos, radius


def _ensure_ember_spheres(stage, anchor: Gf.Vec3f) -> list[str]:
    """Emissive Sphere meshes — RTX renders fire reliably (Points often go black)."""
    global _ember_sphere_paths, _ember_base_local
    if stage.GetPrimAtPath(FX_EMBER_ROOT).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[FX_EMBER_ROOT])
    stage.DefinePrim(Sdf.Path(FX_EMBER_ROOT), "Xform")
    _ember_base_local = _ember_layout(stage, anchor)
    paths: list[str] = []
    for i, pos in enumerate(_ember_base_local):
        spath = f"{FX_EMBER_ROOT}/S{i:02d}"
        paths.append(spath)
        if stage.GetPrimAtPath(spath).IsValid():
            sph = UsdGeom.Sphere.Get(stage, spath)
        else:
            sph = UsdGeom.Sphere.Define(stage, spath)
        sph.CreateRadiusAttr(EMBER_RADIUS)
        xf = UsdGeom.Xformable(sph)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp().Set(pos)
        _bind_material(stage, spath, EMBER_MAT)
        UsdGeom.Imageable(sph.GetPrim()).MakeInvisible()
    _ember_sphere_paths = paths
    return paths


def _set_ember_visible(stage, on: bool) -> None:
    root = stage.GetPrimAtPath(FX_EMBER_ROOT)
    if root and root.IsValid():
        UsdGeom.Imageable(root).MakeVisible() if on else UsdGeom.Imageable(root).MakeInvisible()
    for spath in _ember_sphere_paths:
        prim = stage.GetPrimAtPath(spath)
        if prim and prim.IsValid():
            UsdGeom.Imageable(prim).MakeVisible() if on else UsdGeom.Imageable(prim).MakeInvisible()


def _ensure_fx_rig(stage) -> None:
    global _smoke_base_local
    parent = FX_ROOT.rsplit("/", 1)[0]
    if not stage.GetPrimAtPath(parent).IsValid():
        raise RuntimeError(f"Missing parent for FX: {parent}")

    if not stage.GetPrimAtPath(FX_ROOT).IsValid():
        stage.DefinePrim(Sdf.Path(FX_ROOT), "Xform")

    for legacy in (
        "/World/p1/MixFx/FireLight",
        "/World/p1/MixFx/FireCore",
        "/World/p1/MixFx/FireGlow",
        "/World/p1/MixFx/EmberPoints",
        "/World/p1/MixFx/SmokePoints",
    ):
        if stage.GetPrimAtPath(legacy).IsValid():
            omni.kit.commands.execute("DeletePrims", paths=[legacy])

    anchor = _fx_anchor_local(stage)

    _ensure_smoke_material(stage)
    _ensure_ember_material(stage)
    _define_rect_fire_light(stage, anchor)
    _ensure_ember_spheres(stage, anchor)
    _ensure_smoke_spheres(stage, anchor)

    print(f"[OK] FX rig at local ({anchor[0]:.1f},{anchor[1]:.1f},{anchor[2]:.1f})")
    up = _world_up(stage)
    ua = "Y" if up[1] > 0.5 else "Z"
    print(f"     stage up={ua}-up  fire={len(_ember_sphere_paths)} spheres  smoke={len(_smoke_sphere_paths)} pbr spheres")


def setup_mix_fire_smoke() -> None:
    if omni.timeline.get_timeline_interface().is_playing():
        print("[ERR] Stop timeline first, then setup_mix_fire_smoke()")
        return
    stage = _stage()
    print("=== setup_mix_fire_smoke ===")
    _link_set(SET_A, PS_A)
    _link_set(SET_B, PS_B)
    _enable_isosurface(PS_A)
    _enable_isosurface(PS_B)
    _bind_mat(PS_A, MAT_A)
    _bind_mat(PS_B, MAT_B)
    _set_shader_color(SHADER_A, COLOR_RED)
    _set_shader_color(SHADER_B, COLOR_BLUE)
    _ensure_fx_rig(stage)
    print("Done. Play -> mix_fx_start()")


def _positions_sampled(stage, set_path: str):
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
    if n <= MAX_SAMPLES:
        return list(pos)
    step = max(1, n // MAX_SAMPLES)
    return [pos[i] for i in range(0, n, step)][:MAX_SAMPLES]


def _has_contact(pos_a, pos_b, radius: float) -> bool:
    if not pos_a or not pos_b:
        return False
    r2 = radius * radius
    if _HAS_NUMPY:
        a = np.asarray([[p[0], p[1], p[2]] for p in pos_a], dtype=np.float32)
        b = np.asarray([[p[0], p[1], p[2]] for p in pos_b], dtype=np.float32)
        diff = a[:, None, :] - b[None, :, :]
        return bool(np.any(np.sum(diff * diff, axis=2) <= r2))
    for pa in pos_a:
        for pb in pos_b:
            dx, dy, dz = pa[0] - pb[0], pa[1] - pb[1], pa[2] - pb[2]
            if dx * dx + dy * dy + dz * dz <= r2:
                return True
    return False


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


def _dist3(a: Gf.Vec3f, b: Gf.Vec3f) -> float:
    dx, dy, dz = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return (dx * dx + dy * dy + dz * dz) ** 0.5


def _set_fire_fx(stage, on: bool, intensity_scale: float = 1.0) -> None:
    rect = UsdLux.RectLight.Get(stage, FX_LIGHT_RECT)
    if rect:
        if on:
            rect.GetIntensityAttr().Set(FIRE_INTENSITY * intensity_scale)
        else:
            rect.GetIntensityAttr().Set(0.0)
    _set_ember_visible(stage, on)
    if on:
        for i, spath in enumerate(_ember_sphere_paths):
            if i < len(_ember_base_local):
                sph = UsdGeom.Sphere.Get(stage, spath)
                if sph:
                    xf = UsdGeom.Xformable(sph)
                    xf.ClearXformOpOrder()
                    xf.AddTranslateOp().Set(_ember_base_local[i])


def _show_fx(stage, on: bool) -> None:
    _sync_fx_path_cache(stage)
    _set_fire_fx(stage, on)
    if on:
        _update_smoke_spheres(stage)
    else:
        _set_smoke_visible(stage, False)


def _animate_fx(stage) -> None:
    global _fx_phase
    _fx_phase += FX_ANIM_SPEED
    flicker = 1.0 + FIRE_FLICKER * (0.5 + 0.5 * ((_fx_phase * 4.7) % 1.0))
    pulse = 1.0 + 0.35 * (0.5 + 0.5 * ((_fx_phase * 2.9) % 1.0))
    burst = 1.0 + 0.25 * (0.5 + 0.5 * ((_fx_phase * 6.3) % 1.0))

    rect = UsdLux.RectLight.Get(stage, FX_LIGHT_RECT)
    if rect:
        rect.GetIntensityAttr().Set(FIRE_INTENSITY * flicker * pulse * (1.0 + 0.2 * burst))
        rect.GetColorAttr().Set(
            Gf.Vec3f(
                1.0,
                0.35 + 0.25 * (0.5 + 0.5 * ((_fx_phase * 5.1) % 1.0)),
                0.04 + 0.12 * (0.5 + 0.5 * ((_fx_phase * 3.7) % 1.0)),
            )
        )
        rect.GetWidthAttr().Set(FIRE_RECT_SIZE * (0.9 + 0.45 * pulse))
        rect.GetHeightAttr().Set(FIRE_RECT_SIZE * (0.9 + 0.45 * pulse))

    embers = _ember_sphere_paths
    if embers and _ember_base_local:
        for i, spath in enumerate(embers):
            if i >= len(_ember_base_local):
                break
            base = _ember_base_local[i]
            sph = UsdGeom.Sphere.Get(stage, spath)
            if not sph:
                continue
            jit = 0.12 * math.sin(_fx_phase * 7.3 + i * 1.1)
            pos = Gf.Vec3f(
                base[0] + jit * 0.5,
                base[1] + jit * 0.35,
                base[2] + jit * 0.45,
            )
            xf = UsdGeom.Xformable(sph)
            xf.ClearXformOpOrder()
            xf.AddTranslateOp().Set(pos)
            r = EMBER_RADIUS * (0.85 + EMBER_PULSE * flicker * (0.5 + 0.5 * math.sin(_fx_phase * 5.5 + i)))
            sph.GetRadiusAttr().Set(r)

    _update_smoke_spheres(stage)


def _trigger_mix_fx(stage) -> None:
    global _triggered, _fx_active, _fx_phase
    if _triggered:
        return
    _triggered = True
    _fx_active = True
    _fx_phase = 0.0
    sa, sb = _resolve_shaders(stage)
    _set_shader_color(sa, COLOR_MIX)
    _set_shader_color(sb, COLOR_MIX)
    _show_fx(stage, True)
    print(f"[OK] MIX FX: purple + fire + smoke  (smoke={len(_smoke_sphere_paths)} spheres)")


def mix_fx_update() -> bool:
    global _seen_separated, _fx_active
    stage = _stage()
    if _fx_active:
        _animate_fx(stage)
        return True
    if _triggered:
        return True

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
        _trigger_mix_fx(stage)
        return True
    return False


def mix_fx_reset() -> None:
    global _triggered, _seen_separated, _shader_paths, _fx_active, _fx_phase, _frame_counter
    stage = _stage()
    _shader_paths = None
    _fx_active = False
    _fx_phase = 0.0
    _frame_counter = 0
    sa, sb = _resolve_shaders(stage)
    _set_shader_color(sa, COLOR_RED)
    _set_shader_color(sb, COLOR_BLUE)
    _show_fx(stage, False)
    _triggered = False
    _seen_separated = False
    print("[OK] mix FX reset")


def _on_timeline_stop(_event) -> None:
    mix_fx_reset()


def _on_update(_event) -> None:
    global _frame_counter
    if not omni.timeline.get_timeline_interface().is_playing():
        return
    _frame_counter += 1
    if _fx_active or _frame_counter % UPDATE_INTERVAL == 0:
        mix_fx_update()


def mix_fx_start() -> None:
    global _subscription, _timeline_sub, _frame_counter, _triggered, _seen_separated, _shader_paths, _fx_active
    _stop_listeners()
    _frame_counter = 0
    _triggered = False
    _fx_active = False
    _seen_separated = not REQUIRE_SEPARATION
    _shader_paths = None

    stage = _stage()
    if not stage.GetPrimAtPath(FX_ROOT).IsValid():
        print("[WARN] run setup_mix_fire_smoke() first")
    else:
        _ensure_fx_rig(stage)

    _subscription = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
        _on_update, name="mix_fire_smoke"
    )
    _timeline_sub = omni.timeline.get_timeline_interface().get_timeline_event_stream().create_subscription_to_pop_by_type(
        int(omni.timeline.TimelineEventType.STOP),
        _on_timeline_stop,
    )
    print("mix_fx_start: waiting for mix (separate first, then contact)")
    if not omni.timeline.get_timeline_interface().is_playing():
        print("[WARN] Press Play")


def mix_fx_stop() -> None:
    global _subscription, _timeline_sub
    _stop_listeners()
    mix_fx_reset()
    print("mix_fx stopped")


def mix_fx_force() -> None:
    stage = _stage()
    if not stage.GetPrimAtPath(FX_ROOT).IsValid():
        setup_mix_fire_smoke()
        stage = _stage()
    else:
        _sync_fx_path_cache(stage)
        if not _smoke_sphere_paths or not stage.GetPrimAtPath(FX_SMOKE_ROOT).IsValid():
            _ensure_fx_rig(stage)
        else:
            _ensure_smoke_material(stage)
            for spath in _smoke_sphere_paths:
                _bind_material(stage, spath, SMOKE_MAT)
    _resolve_shaders(stage)
    global _triggered, _seen_separated
    _triggered = False
    _seen_separated = True
    _trigger_mix_fx(stage)


def mix_fx_bootstrap() -> None:
    """One-shot: Stop -> reset -> setup -> start. Paste-friendly entry for Script Editor."""
    tl = omni.timeline.get_timeline_interface()
    if tl.is_playing():
        tl.stop()
        print("[OK] auto-stopped timeline (setup must run while Stop)")
    mix_fx_reset()
    setup_mix_fire_smoke()
    mix_fx_start()
    print("Now press Play, then pull dividers apart and mix liquids.")
