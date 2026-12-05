---
name: paperless-ipad-practice
description: 无纸化 iPad 局域网刷题与笔迹同步技能。在整理完错题或生成练习卷后，自动编译交互式 HTML 刷题网页（带手写白板与笔迹持久化），确保局域网服务在后台运行，并输出真实局域网 IP 访问地址供 iPad Safari 直接刷题。
---

# 无纸化 iPad 局域网刷题技能 (paperless-ipad-practice)

本技能将“错题整理”与“iPad/平板无纸化手写刷题”无缝衔接，做到放完错题、整理完毕后立即可在 iPad 上提笔重做并自动保存笔迹。

---

## 核心执行流程

### 1. 编译交互式刷题网页（全学科通用手写笔与笔迹保存）
运行编译脚本，按**录入日期**及**学科分类**（语文、数学、物理、英语、化学等所有学科一视同仁）生成带有 HTML5 Canvas 整题手写批注白板（支持 Apple Pencil 压感、防误触、全屏作答）、防偷看解析、变式题交互及服务端笔迹同步功能的网页：
```bash
python scripts/build_practice.py
```
- **全学科标配**：无论任何学科的错题（包括语文阅读/古诗文、英语、数学、物理、化学等），每道题均标配整题覆盖式手写白板与笔迹持久化保存。
- 所有待复习错题将按录入日期与科目切分输出至 `03_Practice_HTML/`（另附全量汇总卷与 Anki CSV）。

### 2. 启动或检查局域网服务 (`scripts/serve_practice.py`)
1. 先检查本机 `8080` 端口是否已在监听（避免重复启动冲突）：
   ```powershell
   netstat -ano | findstr ":8080" | findstr "LISTENING"
   ```
2. 若未运行，使用后台守护模式（`IsDaemon: true`）启动服务：
   ```bash
   python scripts/serve_practice.py
   ```
3. 获取本机**真实局域网 Wi-Fi/以太网 IPv4 地址**（注意排除代理虚拟网卡如 `198.18.0.1` 及 VMware 虚拟网卡）：
   ```powershell
   ipconfig | findstr /i "IPv4"
   ```

### 3. 云端自动同步（不开电脑也能刷题）
若当前工作区已配置 GitHub 远程仓库（`.git` 且存在 `origin`），在编译完练习卷后自动执行云端推送：
```bash
python scripts/sync_to_cloud.py
```
推送成功后，iPad 即使在电脑关机或离线状态下，也能通过 GitHub Pages / Cloudflare Pages 固定网址及 PWA 离线缓存随时刷题。

### 4. 向用户汇报 iPad 访问入口
向用户清晰展示：
- **iPad Safari 访问地址**：`http://<真实局域网IP>:8080/`（局域网同步模式）或对应的云端固定网址；
- **功能提示**：打开首页目录即可按科目/日期点选错题卷；支持全屏手写批注，笔迹与“已掌握”状态自动保存。
