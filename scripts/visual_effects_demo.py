"""
Isaac Sim 视觉效果入门示例
- 彩色动态灯光
- 旋转几何体
- 地面反射
"""

import os

os.environ["OMNI_KIT_ACCEPT_EULA"] = "YES"

from isaacsim import SimulationApp

simulation_app = SimulationApp({"headless": False, "width": 1280, "height": 720})

import math

import numpy as np
from isaacsim.core.api import World
from isaacsim.core.api.objects import DynamicCuboid
from pxr import Gf, UsdGeom, UsdLux

world = World(stage_units_in_meters=1.0)
world.scene.add_default_ground_plane()

stage = world.stage

# 添加方向光
distant_light = UsdLux.DistantLight.Define(stage, "/World/DistantLight")
distant_light.CreateIntensityAttr(3000)
distant_light.AddTranslateOp().Set(Gf.Vec3f(5, 5, 10))
distant_light.AddRotateXYZOp().Set(Gf.Vec3f(-45, 45, 0))

# 添加彩色点光源
for i, color in enumerate([(1, 0.2, 0.2), (0.2, 1, 0.2), (0.2, 0.4, 1)]):
    light = UsdLux.SphereLight.Define(stage, f"/World/PointLight_{i}")
    light.CreateIntensityAttr(50000)
    light.CreateColorAttr(Gf.Vec3f(*color))
    light.CreateRadiusAttr(0.1)
    xform = UsdGeom.Xformable(light)
    xform.AddTranslateOp().Set(Gf.Vec3f(2 * math.cos(i * 2.1), 2 * math.sin(i * 2.1), 2.5))

# 添加旋转立方体
cube = world.scene.add(
    DynamicCuboid(
        prim_path="/World/ColorCube",
        name="color_cube",
        position=np.array([0, 0, 1.0]),
        scale=np.array([0.5, 0.5, 0.5]),
        color=np.array([0.8, 0.3, 0.9]),
    )
)

world.reset()
print("视觉效果 Demo 已启动，关闭窗口即可退出。")

frame = 0
while simulation_app.is_running():
    world.step(render=True)
    frame += 1

    # 点光源绕圈运动
    for i in range(3):
        light = UsdLux.SphereLight.Get(stage, f"/World/PointLight_{i}")
        xform = UsdGeom.Xformable(light)
        angle = frame * 0.02 + i * 2.1
        xform.GetTranslateOp().Set(Gf.Vec3f(2.5 * math.cos(angle), 2.5 * math.sin(angle), 2.0 + 0.3 * math.sin(frame * 0.05)))

    # 立方体旋转
    cube.set_world_pose(
        position=np.array([0, 0, 1.0 + 0.2 * math.sin(frame * 0.03)]),
        orientation=np.array([
            math.cos(frame * 0.01),
            math.sin(frame * 0.015),
            math.sin(frame * 0.012),
            math.cos(frame * 0.008),
        ]),
    )

simulation_app.close()
