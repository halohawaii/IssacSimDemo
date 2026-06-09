# Isaac Sim 流体混合 Demo

双液混合视觉效果：沉淀反应（CuOH₂）与混合火光冒烟。基于 **Isaac Sim 4.5.0** + **Python 3.10**。

## 版本与启动

| 项目 | 说明 |
|------|------|
| Isaac Sim | **4.5.0**（Full 版本） |
| 启动入口 | **`run_isaacsim_full.bat`**（`isaacsim.exp.full`，含完整扩展与渲染能力） |
| Python | 3.10 |

首次使用需先安装环境：

```bat
setup_env.bat
```

日常启动 Isaac Sim：

```bat
run_isaacsim_full.bat
```

> 请勿用 `run_isaacsim.bat`（Base 版）跑本 Demo，流体与特效依赖 Full 套件。

## 场景文件

Demo 场景位于 **`fluid/`** 目录：

| 文件 | 效果 |
|------|------|
| `fluid/CuOH2.usd` | 双液混合 → 变色 + **沉淀** |
| `fluid/Smoke.usd` | 双液混合 → 变色 + **火光 + 烟雾** |

在 Isaac Sim 中通过 **File → Open** 分别打开上述 USD（两个场景独立演示，各开一次即可）。

## 操作步骤

### 1. 修改脚本中的项目根路径

打开 `scripts/` 下对应脚本模板，将 `#rootPath` 一行改为你本机 **IssacSimDemo 根目录** 的绝对路径：

- 沉淀场景 → [`scripts/SedimentScript.txt`](scripts/SedimentScript.txt)
- 烟雾场景 → [`scripts/SmokeScript.txt`](scripts/SmokeScript.txt)

示例（把路径换成你的实际位置）：

```python
os.chdir(r"d:/portfolio/IssacSimDemo")  # rootPath
```

### 2. 在 Script Editor 中运行

1. 启动 **`run_isaacsim_full.bat`**
2. 打开对应 USD（`CuOH2.usd` 或 `Smoke.usd`）
3. 菜单 **Window → Script Editor**
4. 将修改后的 **整段代码** 复制粘贴到 Script Editor
5. 点击 **Run**（或 Ctrl+Enter）执行

**沉淀（CuOH₂）** — 推荐用 `precipitate_bootstrap()`（会自动 Stop 再 setup）：

```python
import os
os.chdir(r"<你的项目根路径>")

exec(open("scripts/mix_precipitate_demo.py", encoding="utf-8").read())
precipitate_bootstrap()   # Stop -> reset -> setup -> start
```

**火光烟雾（Smoke）** — 推荐用 `mix_fx_bootstrap()`（会自动 Stop 再 setup）：

```python
import os
os.chdir(r"<你的项目根路径>")

exec(open("scripts/mix_fire_smoke_demo.py", encoding="utf-8").read())
mix_fx_bootstrap()   # Stop -> reset -> setup -> start
```

> CuOH₂ / Smoke 的 `*_bootstrap()` 都会在 setup 前自动 Stop。

### 3. Play 并触发效果

1. 点击时间轴 **Play**
2. 用鼠标拖动场景中的 **两块隔板**，将两侧液体隔开后再靠拢混合
3. 液体接触后自动触发：
   - **CuOH₂**：混合变色 + 颗粒沉淀
   - **Smoke**：混合变紫 + 火光 + 上升烟雾

4. **Stop** 会恢复红/蓝颜色并隐藏沉淀/烟雾（Console 打印 `[OK] reset...`）。**液体粒子位置不会回到初始**——要完全重来请重新 Open USD 或保存场景后 Reload。

## 目录结构（简要）

```
IssacSimDemo/
├── fluid/
│   ├── CuOH2.usd          # 沉淀 Demo 场景
│   └── Smoke.usd          # 火光烟雾 Demo 场景
├── scripts/
│   ├── SedimentScript.txt # 沉淀 Script Editor 模板
│   ├── SmokeScript.txt    # 烟雾 Script Editor 模板
│   ├── mix_precipitate_demo.py
│   └── mix_fire_smoke_demo.py
├── run_isaacsim_full.bat  # 推荐启动方式
└── setup_env.bat          # 首次环境安装
```

## 常见问题

**CuOH₂ 卡死 / 无响应**

1. **Play 状态下 Run 脚本** — 改用 `precipitate_bootstrap()`，或先手动 **Stop** 再 Run  
2. **混合瞬间卡住** — 旧逻辑会在沉淀触发时 Stop→Play 重建物理；现已改为原地启用颗粒。仍卡则设 `SEDIMENT_PHYSICS = False`（只变色、无颗粒）  
3. **Play 后整体很卡** — 双流体 + Isosurface 吃 GPU；视口切 **RTX - Minimal** 或降分辨率

**Script Editor 报找不到脚本**

确认 `os.chdir(...)` 指向包含 `scripts/` 的项目根目录。

**Play 后无反应**

先 **Stop** → 重新 Run `precipitate_bootstrap()` 或 `mix_fx_bootstrap()` → **Play** → 两块隔板先 **拉开** 再让液体接触。

**Stop 后颜色/特效没恢复**

需重新 Run 脚本加载最新代码，并确认 `precipitate_start()` / `mix_fx_start()` 已执行。Stop 成功时 Console 应出现 `[OK] reset...` 或 `[OK] mix FX reset`。

**仿真卡顿（通用）**

流体 + Isosurface + RTX 渲染较吃 GPU；Full 版 + 高分辨率窗口会更慢。

