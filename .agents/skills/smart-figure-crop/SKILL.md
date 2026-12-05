---
name: smart-figure-crop
description: 错题配图智能处理技能。遇到数学几何、函数图像、坐标系及常规物理示意图时，优先用 Python (matplotlib) 重绘为纯白底高清矢量图；仅对无法重绘的复杂实物图使用 OpenCV 一次裁剪，绝不回读循环。
---

# 智能配图处理准则 (smart-figure-crop)

当你处理包含几何图、函数图像、电路图、实验图等试题照片时，必须遵守本技能定义的配图生成规范。

---

## 核心执行原则

### 1. 矢量重绘优先原则 (Vector Redraw First)
- **不要直接使用模糊/带阴影的原图截图**：只要题目配图是**数学几何图形、平面直角坐标系、函数图象、网格图、统计图，或常规物理示意图（如平面镜、光路图、受力图、$x-t$ / $v-t$ 图像、电路图）**，必须优先使用 **Python (`matplotlib`)** 直接绘制成**纯白底、无阴影、高清印刷级矢量图**并保存至 `assets/`（`dpi=300, facecolor='white'`）。
- **方向与比例严格一致**：重绘时务必对照原图，确保坐标轴朝向、字母标注位置（如 $A, B, C, O$）、虚实线及直角符号与书本原图方向完全一致。

### 2. 复杂实物图兜底裁剪 (Fallback OpenCV Crop)
- 仅当原图是无法用代码重绘的复杂图形（如复杂实物实验装置、生物结构图、地理等高线/地图等）时，才使用 `scripts/image_helper.py crop` 进行裁剪。
- **宽松粗选 & 严禁循环回读 (Zero Re-read Policy)**：
  - 给出包含插图的宽松归一化坐标 `[ymin, xmin, ymax, xmax]`（0~1000，向外留出 5%~10% 边距），严禁提前查询原图分辨率；
  - 仅执行**唯一一次**裁剪命令（底层 OpenCV 会自动抹除红笔批注、紧缩白边并补齐 `15px` 白边）；
  - **绝对禁止**在裁剪后使用 `read_file` / `Analyze` 二次读取小图或微调重裁，执行完毕立即写入 Markdown。

---

## 标准调用模版

- **方式 A（推荐，Python 矢量重绘）**：编写一次性 Python 脚本用 `matplotlib` 精确绘制并输出至 `assets/{YYYYMMDD}_{考点缩写}_fig.png`。
- **方式 B（仅限无法重绘的复杂实物图）**：
```bash
python scripts/image_helper.py crop --input "00_Inbox/xxx.png" --output "assets/{YYYYMMDD}_{考点缩写}_fig.png" --box "ymin,xmin,ymax,xmax"
```
