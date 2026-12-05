---
description: 扫描 00_Inbox 目录中的手机错题照片，极速完成图像增强/智能裁剪、纯净题干提取、错因诊断及分类归档
---

# 错题处理工作流 (process-mistakes.md)

当你需要整理手机同步到电脑的错题照片时，请执行此工作流。

## 执行步骤

### 步骤 1：扫描收件箱
检查 `00_Inbox/` 目录下的待处理图片文件：
- 支持格式：`.jpg`, `.jpeg`, `.png`, `.heic`, `.webp`
- 若该目录为空或无有效图片文件，立即向用户提示：`00_Inbox/ 暂无待处理照片，请将手机错题照片放入该目录后再运行`，并结束流程。

### 步骤 2：配图高清重绘或极速提取（严格遵守 smart-figure-crop 规范）
针对发现的错题照片：
1. **去阴影判断**（仅当需要提高原图可读性时）：
   - 若拍摄光线过暗或有严重阴影影响读题，调用增强命令：
     ```bash
     python scripts/image_helper.py enhance --input "00_Inbox/xxx.jpg" --output "00_Inbox/enhanced_xxx.jpg"
     ```
2. **优先矢量重绘（Vector Redraw First）**：
   - 若题目包含**几何图形、函数图象、坐标系网格或常规物理示意图**，**不要直接使用原图截图**，请使用 Python (`matplotlib`) 严格按照原图方向与几何关系，重绘为纯白底高清矢量图保存至 `assets/{YYYYMMDD}_{考点缩写}_fig.png`。
3. **复杂实物图兜底裁剪（Zero Re-read & Generous Box）**：
   - 仅当插图属于无法代码重绘的复杂实物/生物/地理图时，提供一个宽松的归一化粗框 `[ymin, xmin, ymax, xmax]`，运行**唯一一次**裁剪脚本（严禁提前查尺寸，严禁裁剪后二次回读）：
     ```bash
     python scripts/image_helper.py crop --input "00_Inbox/xxx.png" --output "assets/{YYYYMMDD}_{考点缩写}_fig.png" --box "ymin,xmin,ymax,xmax"
     ```

### 步骤 3：多模态解析与规范录入
严格遵循 `.agents/rules/mistake-guide.md` 规范：
1. 严格剥离印刷体题干与学生手写演算/批注，【原题重现】仅保留纯净题目与选项。
2. 观察原图中的手写笔迹（红叉、问号、停顿与算式），深度剖析错因。
3. 给出分步标准答案、考前秒杀/复盘口诀，并设计 1 道变式练习题。
4. 确定所属科目（如数学、物理、化学、英语等），以追加模式（Append）写入或更新对应的文档：
   - 目标路径：`02_Mistakes_MD/{科目}_错题集.md`
   - 每题使用标准二级标题 `## [YYYY-MM-DD] 考点名称`，包含完整的 YAML 属性与 5 大标准板块。

### 步骤 4：原图归档与重命名
题目录入完成后：
1. 根据科目和核心考点生成规范化文件名：`YYYYMMDD_{科目}_{核心考点}.后缀`；
2. 将原图从 `00_Inbox/` 移动至 `01_Processed/` 目录完成归档；
3. 更新对应 Markdown 中的 `source_img` 属性为归档后的实际相对路径。

### 步骤 5：同步刷题服务与完成汇报
1. 调用 `paperless-ipad-practice` 技能：运行 `python scripts/build_practice.py` 更新当日无纸化交互重做卷，并确认 `scripts/serve_practice.py` 局域网服务处于运行状态（若未启动则后台启动）；
2. 在对话中向用户简要汇报：
   - 本次处理的错题总数、涉及科目与核心考点；
   - Markdown 错题本路径及归档原图路径；
   - **iPad 局域网直接刷题地址**（`http://<真实局域网IP>:8080/`）。
