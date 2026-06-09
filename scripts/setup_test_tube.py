# -*- coding: utf-8 -*-
"""Test tube prefab: smooth mesh + glass + collision.

  exec(open(r"d:/portfolio/IssacSimDemo/scripts/setup_test_tube.py", encoding="utf-8").read())
  build_test_tube_prefab()    # from FBX -> prefabs/testTube.usda
  spawn_test_tube()             # instance in scene

Set TUBE_ROOT if you already placed the mesh in Stage manually.
"""

from __future__ import annotations

import os

import omni.kit.commands
import omni.usd
from omni.physxcommands import SetStaticColliderCommand
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

PROJECT_ROOT = r"d:/portfolio/IssacSimDemo"
FBX_PATH = os.path.join(PROJECT_ROOT, "models", "testTube.fbx")
PREFAB_USD = os.path.join(PROJECT_ROOT, "prefabs", "testTube.usda")

PREFAB_NAME = "TestTube"
STAGING_ROOT = f"/World/Prefabs/{PREFAB_NAME}"
GLASS_MAT_PATH = f"{STAGING_ROOT}/Looks/Glass"

# smooth: Catmull-Clark on mesh
ENABLE_SUBDIV = True

# glass
GLASS_COLOR = Gf.Vec3f(0.92, 0.96, 1.0)
GLASS_IOR = 1.45
GLASS_DEPTH = 0.35

# collision
COLLISION_APPROX = "none"  # static triangle mesh


def _stage():
    stage = omni.usd.get_context().get_stage()
    if stage is None:
        raise RuntimeError("No stage open")
    return stage


def _set_translate(prim, xyz: Gf.Vec3d) -> None:
    xf = UsdGeom.Xformable(prim)
    for op in xf.GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
            op.Set(xyz)
            return
    xf.AddTranslateOp().Set(xyz)


def _list_meshes(stage, root: str) -> list[str]:
    prim = stage.GetPrimAtPath(root)
    if not prim.IsValid():
        return []
    skip = ("/Looks/",)
    return [
        str(p.GetPath())
        for p in Usd.PrimRange(prim)
        if p.IsA(UsdGeom.Mesh) and not any(s in str(p.GetPath()) for s in skip)
    ]


def _apply_smooth(mesh_path: str) -> None:
    mesh = UsdGeom.Mesh.Get(_stage(), mesh_path)
    if not mesh:
        return
    mesh.CreateSubdivisionSchemeAttr().Set(UsdGeom.Tokens.catmullClark)
    mesh.CreateInterpolateBoundaryAttr().Set(UsdGeom.Tokens.edgeAndCorner)
    mesh.CreateTriangleSubdivisionRuleAttr().Set(UsdGeom.Tokens.catmullClark)


def _create_glass(stage, mat_path: str = GLASS_MAT_PATH) -> str:
    looks = mat_path.rsplit("/", 1)[0]
    if not stage.GetPrimAtPath(looks).IsValid():
        stage.DefinePrim(Sdf.Path(looks), "Scope")
    if stage.GetPrimAtPath(mat_path).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[mat_path])

    created: list[str] = []
    omni.kit.commands.execute(
        "CreateAndBindMdlMaterialFromLibrary",
        mdl_name="OmniGlass.mdl",
        mtl_name="OmniGlass",
        mtl_created_list=created,
        bind_selected_prims=False,
        select_new_prim=False,
    )
    src = created[0]
    if src != mat_path:
        omni.kit.commands.execute("MovePrims", paths_to_move={src: mat_path})

    mat = stage.GetPrimAtPath(mat_path)
    omni.usd.create_material_input(mat, "glass_color", GLASS_COLOR, Sdf.ValueTypeNames.Color3f)
    omni.usd.create_material_input(mat, "glass_ior", GLASS_IOR, Sdf.ValueTypeNames.Float)
    omni.usd.create_material_input(mat, "depth", GLASS_DEPTH, Sdf.ValueTypeNames.Float)
    omni.usd.create_material_input(mat, "thin_walled", False, Sdf.ValueTypeNames.Bool)
    print(f"[OK] glass: {mat_path}")
    return mat_path


def _bind_glass(stage, root: str, mat_path: str) -> None:
    scope = mat_path.rsplit("/", 1)[0]
    for mp in _list_meshes(stage, root):
        omni.kit.commands.execute(
            "BindMaterialCommand",
            prim_path=mp,
            material_path=scope,
            strength=UsdShade.Tokens.strongerThanDescendants,
        )
        print(f"[OK] glass bound: {mp}")


def _apply_collision(stage, root: str) -> None:
    meshes = _list_meshes(stage, root)
    if not meshes:
        SetStaticColliderCommand.execute(root, COLLISION_APPROX)
        print(f"[OK] collider on root: {root}")
        return
    for mp in meshes:
        SetStaticColliderCommand.execute(mp, COLLISION_APPROX)
        print(f"[OK] collider: {mp}")


def _reference_fbx(stage, root: str, fbx: str) -> None:
    if not os.path.isfile(fbx):
        raise FileNotFoundError(f"FBX not found: {fbx}")
    prim = stage.GetPrimAtPath(root)
    if not prim.IsValid():
        prim = stage.DefinePrim(Sdf.Path(root), "Xform")
    refs = prim.GetReferences()
    refs.ClearReferences()
    refs.AddReference(os.path.abspath(fbx))
    print(f"[OK] FBX: {fbx}")


def _export_prefab(stage, src: str, dst: str) -> str:
    dst = os.path.abspath(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    dst_root = f"/{PREFAB_NAME}"
    layer = Sdf.Layer.CreateNew(dst)
    Sdf.CopySpec(stage.GetRootLayer(), src, layer, dst_root)
    layer.defaultPrim = PREFAB_NAME
    # relative FBX path inside prefab
    fbx_rel = os.path.relpath(os.path.abspath(FBX_PATH), os.path.dirname(dst)).replace("\\", "/")
    spec = layer.GetPrimAtPath(dst_root)
    if spec and spec.referenceList.prependedItems:
        spec.referenceList.prependedItems = [Sdf.Reference(fbx_rel, spec.referenceList.prependedItems[0].primPath)]
    layer.Save()
    print(f"[OK] prefab: {dst}")
    return dst


def build_test_tube_prefab(
    fbx_path: str | None = None,
    root: str = STAGING_ROOT,
    spawn: bool = True,
) -> str:
    """FBX -> smooth + glass + collision -> prefabs/testTube.usda"""
    stage = _stage()
    fbx = os.path.abspath(fbx_path or FBX_PATH)

    if stage.GetPrimAtPath(root).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[root])

    stage.DefinePrim(Sdf.Path(root), "Xform")
    _reference_fbx(stage, root, fbx)

    if ENABLE_SUBDIV:
        for mp in _list_meshes(stage, root):
            _apply_smooth(mp)
            print(f"[OK] smooth: {mp}")

    _create_glass(stage, GLASS_MAT_PATH)
    _bind_glass(stage, root, GLASS_MAT_PATH)
    _apply_collision(stage, root)

    prefab = _export_prefab(stage, root, PREFAB_USD)
    omni.kit.commands.execute("DeletePrims", paths=[root])

    if spawn:
        spawn_test_tube()

    print("Done: smooth + glass + collision prefab ready.")
    return prefab


def spawn_test_tube(
    instance_path: str | None = None,
    position: tuple[float, float, float] | None = None,
) -> str:
    stage = _stage()
    usd = os.path.abspath(PREFAB_USD)
    if not os.path.isfile(usd):
        raise FileNotFoundError(f"Missing {usd} — run build_test_tube_prefab() first.")

    inst = instance_path or omni.usd.get_stage_next_free_path(stage, "/World/TestTube", True)
    if stage.GetPrimAtPath(inst).IsValid():
        omni.kit.commands.execute("DeletePrims", paths=[inst])

    omni.kit.commands.execute(
        "CreateReferenceCommand",
        usd_context=omni.usd.get_context(),
        path_to=Sdf.Path(inst),
        asset_path=usd,
        instanceable=True,
        select_prim=True,
    )
    if position:
        prim = stage.GetPrimAtPath(inst)
        if prim.IsValid():
            _set_translate(prim, Gf.Vec3d(*position))

    glass = f"{inst}/Looks/Glass"
    if stage.GetPrimAtPath(glass).IsValid():
        _bind_glass(stage, inst, glass)

    print(f"[OK] spawned: {inst}")
    return inst


# aliases
rebuild_test_tube_from_fbx = build_test_tube_prefab
upgrade_test_tube_prefab = build_test_tube_prefab
