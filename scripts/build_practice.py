# -*- coding: utf-8 -*-
"""
build_practice.py
解析 02_Mistakes_MD/ 下的 Markdown 错题本文件：
1. 提取所有 mastery: 待复习 的真实题目条目（含【举一反三】变式题）；
2. 严格按题目录入日期（date）分组（按天生成独立的重做卷与 Anki 文件）；
3. 生成【GoodNotes 级全屏/整题手写批注刷题网页】：
   - 整题覆盖式透明画板：可直接在题干文字上划重点、直接在几何/物理配图上画辅助线、并在下方空白区演算；
   - 支持单题“🖥️ 全屏作答”沉浸模式；
   - 240Hz 高频采样 + 二次贝塞尔曲线中点平滑 + Apple Pencil 压感/速度笔锋；
   - iPad 智能防误触（Apple Pencil 落笔自动锁定仅笔书写，手掌/手指可自然滚动不误触）；
   - 笔迹防抖异步自动保存至电脑硬盘。
4. 导出符合 Anki 导入标准的 UTF-8 CSV 文件。
"""

import os
import re
import csv
import hashlib
import datetime
from pathlib import Path
from collections import defaultdict

BASE_DIR = Path(__file__).resolve().parent.parent
MISTAKES_DIR = BASE_DIR / "02_Mistakes_MD"
OUTPUT_DIR = BASE_DIR / "03_Practice_HTML"


def parse_yaml_block(text, default_date=None):
    """解析题目开头的 YAML 属性块"""
    data = {
        "date": default_date or datetime.date.today().strftime("%Y-%m-%d"),
        "subject": "未分类",
        "topic": "综合考点",
        "error_type": "思路卡壳",
        "mastery": "待复习",
        "source_img": ""
    }
    match = re.search(r"```ya?ml\s*([\s\S]*?)\s*```", text)
    if match:
        yaml_content = match.group(1)
        for line in yaml_content.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                k = key.strip()
                v = val.strip()
                if k in data:
                    data[k] = v
    return data


def extract_section(content, section_name):
    """提取指定 ### 【板块名】 下的内容"""
    pattern = rf"###\s*【{re.escape(section_name)}】\s*([\s\S]*?)(?=###\s*【|\Z)"
    match = re.search(pattern, content)
    if match:
        return match.group(1).strip()
    return ""


def md_to_html_basic(text):
    """将基础 Markdown 语法转换为 HTML（支持填空横线、词性斜体、行内代码与配图），同时完整保留 LaTeX 公式"""
    if not text:
        return ""

    # 1. 临时保护 LaTeX 公式块与行内公式，避免 * 或 _ 被误解析
    math_tokens = []
    def protect_math(m):
        idx = len(math_tokens)
        math_tokens.append(m.group(0))
        return f"@@MATH{idx}@@"

    text = re.sub(r"\$\$[\s\S]*?\$\$|\$[^$\n]+?\$", protect_math, text)

    # 2. 图片
    def img_repl(m):
        src = m.group(1).strip()
        return f'<div class="img-container"><img src="{src}" /></div>'
    text = re.sub(r"!\[.*?\]\((.*?)\)", img_repl, text)

    # 3. 填空横线 `______` 转为宽敞美观的手写横线
    def blank_repl(m):
        n = len(m.group(1))
        if n >= 40:
            return '<span class="blank-line blank-sentence"></span>'
        elif n >= 15:
            return '<span class="blank-line blank-phrase"></span>'
        return '<span class="blank-line blank-word"></span>'
    text = re.sub(r"`(_{4,})`", blank_repl, text)

    # 4. 普通行内代码 `word`
    text = re.sub(r"`([^`]+)`", r'<code class="inline-code">\1</code>', text)

    # 5. 加粗 **text** 与词性斜体 *n.* / *adj.*
    text = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r'<em class="pos-tag">\1</em>', text)

    # 6. 还原 LaTeX 公式
    for idx, tok in enumerate(math_tokens):
        text = text.replace(f"@@MATH{idx}@@", tok)

    lines = text.splitlines()
    html_lines = []
    for line in lines:
        line_s = line.strip()
        if not line_s:
            html_lines.append("<div class='spacer'></div>")
        elif line_s.startswith("<details") or line_s.startswith("</details") or line_s.startswith("<summary"):
            html_lines.append(line_s)
        elif line_s.startswith("- ") or line_s.startswith("• "):
            html_lines.append(f"<li>{line_s[2:]}</li>")
        else:
            p_cls = ' class="dictation-line"' if 'blank-line' in line_s else ''
            html_lines.append(f"<p{p_cls}>{line_s}</p>")

    return "\n".join(html_lines)


def extract_first_image(q_text):
    """提取原题中的首张配图路径，用于悬浮看图浮窗"""
    if not q_text:
        return ""
    m = re.search(r"!\[.*?\]\((.*?)\)", q_text)
    return m.group(1).strip() if m else ""


def split_variation(var_text):
    """拆分变式题的题干与 <details> 解析"""
    if not var_text:
        return "", ""
    m = re.search(r"<details>[\s\S]*?<summary>.*?</summary>([\s\S]*?)</details>", var_text)
    if m:
        var_q = var_text[:m.start()].strip()
        var_a = m.group(1).strip()
        return var_q, var_a
    return var_text.strip(), ""


def load_all_mistakes():
    """遍历 02_Mistakes_MD/ 收集所有待复习题目，并提取所属日期"""
    if not MISTAKES_DIR.exists():
        return []

    mistakes = []
    for md_file in MISTAKES_DIR.glob("*.md"):
        content = md_file.read_text(encoding="utf-8")

        blocks = re.split(r"(?m)^##\s+", content)
        for block in blocks[1:]:
            if not block.strip():
                continue
            lines = block.strip().splitlines()
            header_line = lines[0].strip()
            body = "\n".join(lines[1:])

            date_match = re.search(r"\[(\d{4}-\d{2}-\d{2})\]", header_line)
            found_date = date_match.group(1) if date_match else None

            yaml_data = parse_yaml_block(body, default_date=found_date)
            item_date = yaml_data.get("date") or found_date or datetime.date.today().strftime("%Y-%m-%d")
            yaml_data["date"] = item_date

            q_text = extract_section(body, "原题重现")
            if yaml_data.get("mastery") == "待复习" and q_text:
                diag_text = extract_section(body, "错因诊断")
                sol_text = extract_section(body, "标准解析")
                tip_text = extract_section(body, "核心结论/秒杀技巧")
                var_text = extract_section(body, "举一反三")
                var_q, var_a = split_variation(var_text)

                stable_hash = hashlib.md5(f"{item_date}|{yaml_data['subject']}|{header_line}".encode("utf-8")).hexdigest()[:10]
                mistakes.append({
                    "id": f"q_{stable_hash}",
                    "date": item_date,
                    "title": header_line,
                    "file": md_file.name,
                    "meta": yaml_data,
                    "question": q_text,
                    "diagnosis": diag_text,
                    "solution": sol_text,
                    "tips": tip_text,
                    "variation_q": var_q,
                    "variation_a": var_a,
                })
    return mistakes


def generate_html_exam(mistakes, output_path, subtitle_text, date_label):
    """生成 GoodNotes 级整题批注+全屏手写交互刷题网页"""
    subjects = sorted(set(m["meta"]["subject"] for m in mistakes))
    error_types = sorted(set(m["meta"]["error_type"] for m in mistakes))

    subj_options = "".join(f'<option value="{s}">{s}</option>' for s in subjects)
    err_options = "".join(f'<option value="{e}">{e}</option>' for e in error_types)

    cards_html = []
    for idx, m in enumerate(mistakes, 1):
        q_html = md_to_html_basic(m["question"])
        sol_html = md_to_html_basic(m["solution"])
        diag_html = md_to_html_basic(m["diagnosis"])
        tip_html = md_to_html_basic(m["tips"])
        var_q_html = md_to_html_basic(m["variation_q"])
        var_a_html = md_to_html_basic(m["variation_a"])
        first_img_src = extract_first_image(m["question"])
        safe_img = first_img_src.replace("'", "\\'")

        var_block = ""
        if var_q_html:
            vkey = f"var_{idx}"
            var_block = f"""
            <div class="var-panel hidden" id="var-{idx}">
                <div class="var-header">🔥 【举一反三 · 同类变式巩固】</div>
                <div class="scratchpad-toolbar no-print">
                    <span class="toolbar-label">✏️ 变式批注</span>
                    <div class="toolbar-tools">
                        <button class="tool-btn pen-btn active" data-color="#1e293b" onclick="setPen('{vkey}', '#1e293b', this)" title="黑笔">⚫</button>
                        <button class="tool-btn pen-btn" data-color="#dc2626" onclick="setPen('{vkey}', '#dc2626', this)" title="红笔">🔴</button>
                        <button class="tool-btn pen-btn" data-color="#2563eb" onclick="setPen('{vkey}', '#2563eb', this)" title="蓝笔">🔵</button>
                        <button class="tool-btn" onclick="setHighlighter('{vkey}', this)" title="荧光笔划重点">🖍️</button>
                        <button class="tool-btn" onclick="setEraser('{vkey}', this)" title="整笔橡皮擦">🧹</button>
                        <button class="tool-btn" onclick="setLassoErase('{vkey}', this)" title="画圈擦除">⭕</button>
                        <button class="tool-btn" onclick="setLassoMove('{vkey}', this)" title="套索拖动挪位置">🧲</button>
                        <span class="tool-sep">|</span>
                        <button class="tool-btn size-btn active" data-size="2.0" onclick="setSize('{vkey}', 2.0, this)" title="细笔">细</button>
                        <button class="tool-btn size-btn" data-size="3.2" onclick="setSize('{vkey}', 3.2, this)" title="中笔">中</button>
                        <button class="tool-btn size-btn" data-size="5.0" onclick="setSize('{vkey}', 5.0, this)" title="粗笔">粗</button>
                        <span class="tool-sep">|</span>
                        <button class="tool-btn" onclick="undoCanvas('{vkey}')" title="撤销">↩️</button>
                        <button class="tool-btn" onclick="redoCanvas('{vkey}')" title="重做">↪️</button>
                        <button class="tool-btn" onclick="clearCanvas('{vkey}')" title="清空">🗑️</button>
                        <button class="tool-btn" onclick="toggleScratchSpace('{vkey}', this)" title="加高草稿区">↕️</button>
                    </div>
                </div>
                <div class="drawable-zone" id="zone-{vkey}">
                    <div class="problem-body var-body">{var_q_html}</div>
                    <div class="scratch-space" id="space-{vkey}"></div>
                    <svg class="scratch-canvas no-print" id="canvas-{vkey}" data-id="{m['id']}_var"></svg>
                </div>
                {f'''
                <button class="btn btn-sm btn-outline" onclick="toggleVarAns({idx}, this)">查看变式题解析</button>
                <div class="var-ans hidden" id="var-ans-{idx}">{var_a_html}</div>
                ''' if var_a_html else ''}
            </div>
            """

        card = f"""
        <div class="problem-card" id="card-{idx}" data-idx="{idx}" data-id="{m['id']}" data-subject="{m['meta']['subject']}" data-error="{m['meta']['error_type']}">
            <div class="problem-header">
                <span class="q-num">第 {idx} 题</span>
                <span class="q-tag q-subj">{m['meta']['subject']}</span>
                <span class="q-tag q-topic">{m['meta']['topic']}</span>
                <span class="q-tag q-err">{m['meta']['error_type']}</span>
                <span class="q-tag q-date">{m['date']}</span>
                <button class="btn-fullscreen no-print" onclick="toggleFullscreenCard({idx}, this)" title="全屏沉浸作答">
                    🖥️ 全屏
                </button>
                <button class="btn-mastery no-print" onclick="toggleMastery('{m['id']}', this)" title="点击标记掌握状态">
                    ⬜ 待复习
                </button>
            </div>

            <!-- 精简吸顶画笔工具栏（绝不抖动折行） -->
            <div class="scratchpad-toolbar no-print">
                <span class="toolbar-label">✏️ 批注</span>
                <div class="toolbar-tools">
                    <button class="tool-btn pen-btn active" data-color="#1e293b" onclick="setPen({idx}, '#1e293b', this)" title="黑笔">⚫</button>
                    <button class="tool-btn pen-btn" data-color="#dc2626" onclick="setPen({idx}, '#dc2626', this)" title="红笔">🔴</button>
                    <button class="tool-btn pen-btn" data-color="#2563eb" onclick="setPen({idx}, '#2563eb', this)" title="蓝笔">🔵</button>
                    <button class="tool-btn" onclick="setHighlighter({idx}, this)" title="荧光笔划重点">🖍️</button>
                    <button class="tool-btn" onclick="setEraser({idx}, this)" title="整笔橡皮擦">🧹</button>
                    <button class="tool-btn" onclick="setLassoErase({idx}, this)" title="画圈擦除">⭕</button>
                    <button class="tool-btn" onclick="setLassoMove({idx}, this)" title="套索拖动挪位置">🧲</button>
                    <span class="tool-sep">|</span>
                    <button class="tool-btn size-btn active" data-size="2.0" onclick="setSize({idx}, 2.0, this)" title="细笔">细</button>
                    <button class="tool-btn size-btn" data-size="3.2" onclick="setSize({idx}, 3.2, this)" title="中笔">中</button>
                    <button class="tool-btn size-btn" data-size="5.0" onclick="setSize({idx}, 5.0, this)" title="粗笔">粗</button>
                    <span class="tool-sep">|</span>
                    <button class="tool-btn" onclick="undoCanvas({idx})" title="撤销">↩️</button>
                    <button class="tool-btn" onclick="redoCanvas({idx})" title="重做">↪️</button>
                    <button class="tool-btn" onclick="clearCanvas({idx})" title="清空">🗑️</button>
                    <button class="tool-btn" onclick="toggleScratchSpace({idx}, this)" title="加高草稿区">↕️</button>
                    {f'<span class="tool-sep">|</span><button class="tool-btn pin-fig-btn" onclick="openPinFigure(\'{safe_img}\', \'第 {idx} 题配图\')" title="悬浮画中画看图（写步骤/看解析不丢图）">📌 浮窗</button>' if first_img_src else ''}
                    <button class="tool-btn sol-tool-btn" id="sol-tool-btn-{idx}" onclick="toggleSolution({idx})" title="在右侧抽屉打开错因与解析">👁️ 解析</button>
                </div>
            </div>

            <!-- 整题可手写区域：覆盖题干 + 配图 + 下方演算白板（真矢量 SVG，任意放大不失真） -->
            <div class="drawable-zone" id="zone-{idx}">
                <div class="problem-body">
                    {q_html}
                </div>
                <div class="scratch-space" id="space-{idx}"></div>
                <svg class="scratch-canvas no-print" id="canvas-{idx}" data-id="{m['id']}"></svg>
            </div>

            <!-- 交互操作按钮 -->
            <div class="action-bar no-print">
                <button class="btn btn-primary" id="sol-btn-{idx}" onclick="toggleSolution({idx})">👁️ 查看错因与解析</button>
                {f'<button class="btn btn-accent" onclick="toggleVariation({idx}, this)">🔥 做一道变式题</button>' if var_q_html else ''}
            </div>

            <!-- 解析原位锚点（在右侧抽屉打开期间移入抽屉，关闭后原样归位） -->
            <div class="sol-anchor" id="sol-anchor-{idx}"></div>
            <div class="solution-panel hidden" id="sol-{idx}" data-idx="{idx}" data-qid="{m['id']}" data-img="{safe_img}" data-has-tip="{'1' if tip_html else '0'}">
                <div class="solution-section" data-sec="error">
                    <div class="sec-title error-title">【错因复盘】</div>
                    <div class="sec-content">{diag_html}</div>
                </div>
                <div class="solution-section" data-sec="sol">
                    <div class="sec-title sol-title">
                        <span>【标准解析】</span>
                        {f'<button class="btn-mini-pin no-print" onclick="openPinFigure(\'{safe_img}\', \'第 {idx} 题配图\')">📌 浮窗对照原图</button>' if first_img_src else ''}
                    </div>
                    <div class="sec-content">{sol_html}</div>
                </div>
                {f'''<div class="solution-section" data-sec="tip">
                    <div class="sec-title tip-title">【核心结论 / 秒杀技巧】</div>
                    <div class="sec-content">{tip_html}</div>
                </div>''' if tip_html else ''}
            </div>

            {var_block}
        </div>
        """
        cards_html.append(card)

    exam_name = output_path.stem
    storage_key = f"mistake_mastery_{exam_name}"

    full_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, user-scalable=yes">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="default">
    <title>无纸化错题重做 · {date_label}</title>
    <script>
    window.MathJax = {{
        tex: {{
            inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
            displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']]
        }},
        svg: {{ fontCache: 'global' }}
    }};
    </script>
    <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
    <style>
        @page {{ size: A4; margin: 15mm; }}
        :root {{ --drawer-w: 410px; --drawer-h: 52vh; }}
        * {{ box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
            color: #1f2937;
            line-height: 1.65;
            margin: 0;
            padding: 12px;
            background-color: #f0f4f8;
            -webkit-tap-highlight-color: transparent;
        }}
        .page-container {{
            max-width: 920px;
            margin: 0 auto;
            background: #ffffff;
            padding: 20px 24px;
            border-radius: 12px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.06);
        }}
        .top-nav {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 10px;
            font-size: 13px;
        }}
        .home-link {{
            color: #2563eb;
            text-decoration: none;
            font-weight: 600;
            padding: 5px 12px;
            border-radius: 6px;
            background: #eff6ff;
            display: none;
        }}
        .sync-badge {{
            font-size: 12px;
            color: #64748b;
        }}
        .exam-title {{
            text-align: center;
            font-size: 22px;
            font-weight: 700;
            color: #1e3a5f;
            margin-bottom: 4px;
        }}
        .exam-subtitle {{
            text-align: center;
            font-size: 13px;
            color: #6b7280;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 2px solid #e5e7eb;
        }}

        /* 顶部交互控制栏 */
        .control-bar {{
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 10px 14px;
            margin-bottom: 18px;
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            align-items: center;
            justify-content: space-between;
        }}
        .filter-group, .mode-group {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            align-items: center;
        }}
        .filter-select {{
            padding: 6px 10px;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            font-size: 13px;
            background: #fff;
            color: #334155;
        }}
        .palm-btn {{
            padding: 6px 12px;
            border-radius: 6px;
            border: 1px solid #cbd5e1;
            background: #fff;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            color: #475569;
        }}
        .palm-btn.active {{
            background: #0f766e;
            color: #fff;
            border-color: #0f766e;
        }}
        .progress-pill {{
            font-size: 12.5px;
            background: #e0f2fe;
            color: #0369a1;
            padding: 4px 10px;
            border-radius: 999px;
            font-weight: 600;
        }}

        /* 卡片样式 */
        .problem-card {{
            border: 1.5px solid #e2e8f0;
            border-radius: 10px;
            padding: 16px;
            margin-bottom: 22px;
            background: #fff;
            transition: border-color 0.2s;
            page-break-inside: avoid;
        }}
        .problem-card.mastered {{
            border-color: #86efac;
            background: #f0fdf4;
        }}
        /* 单题全屏沉浸模式（精确对齐非全屏 #zone 宽度 838px，零漂移） */
        .problem-card.fullscreen-mode {{
            position: fixed;
            inset: 0;
            z-index: 9999;
            margin: 0;
            border-radius: 0;
            border: none;
            overflow-y: auto;
            scrollbar-gutter: stable;
            padding: 16px max(16px, calc((100% - 838px) / 2)) 48px max(16px, calc((100% - 838px) / 2));
            background: #ffffff;
        }}
        .problem-header {{
            display: flex;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 10px;
            padding-bottom: 8px;
            border-bottom: 1px dashed #e5e7eb;
        }}
        .q-num {{
            font-weight: 700;
            font-size: 16px;
            color: #1e3a5f;
        }}
        .q-tag {{
            font-size: 11.5px;
            padding: 2px 8px;
            border-radius: 4px;
        }}
        .q-subj {{ background: #dbeafe; color: #1d4ed8; font-weight: 600; }}
        .q-topic {{ background: #dcfce7; color: #15803d; }}
        .q-err {{ background: #fee2e2; color: #b91c1c; }}
        .q-date {{ background: #f1f5f9; color: #64748b; }}

        .btn-fullscreen {{
            margin-left: auto;
            padding: 5px 10px;
            border-radius: 6px;
            border: 1px solid #cbd5e1;
            background: #f8fafc;
            font-size: 12.5px;
            cursor: pointer;
            font-weight: 600;
            color: #334155;
        }}
        .btn-fullscreen.is-fs {{
            background: #1e3a5f;
            color: #fff;
            border-color: #1e3a5f;
        }}
        .btn-mastery {{
            padding: 5px 12px;
            border-radius: 999px;
            border: 1px solid #cbd5e1;
            background: #fff;
            font-size: 12.5px;
            cursor: pointer;
            font-weight: 600;
            color: #475569;
        }}
        .btn-mastery.is-done {{
            background: #16a34a;
            color: #fff;
            border-color: #16a34a;
        }}

        /* 顶部吸顶画笔工具栏 */
        .scratchpad-toolbar {{
            background: #f1f5f9;
            padding: 7px 10px;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 6px;
            border: 1px solid #cbd5e1;
            border-bottom: none;
            border-radius: 8px 8px 0 0;
            position: sticky;
            top: 0;
            z-index: 20;
        }}
        .toolbar-label {{
            font-size: 12px;
            color: #475569;
            font-weight: 600;
        }}
        .save-toast {{
            position: fixed;
            bottom: 18px;
            right: 18px;
            background: rgba(15, 23, 42, 0.78);
            color: #fff;
            font-size: 12px;
            padding: 5px 12px;
            border-radius: 999px;
            pointer-events: none;
            opacity: 0;
            transition: opacity 0.25s ease;
            z-index: 10000;
        }}
        .save-toast.show {{
            opacity: 1;
        }}
        .toolbar-tools {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 4px;
        }}
        .tool-sep {{
            color: #cbd5e1;
            margin: 0 2px;
            font-size: 12px;
        }}
        .tool-btn {{
            padding: 5px 9px;
            font-size: 12.5px;
            border: 1px solid #cbd5e1;
            border-radius: 5px;
            background: #fff;
            cursor: pointer;
            color: #334155;
        }}
        .tool-btn:hover {{ background: #e2e8f0; }}
        .tool-btn.active {{
            background: #1e3a5f;
            color: #fff;
            border-color: #1e3a5f;
        }}

        /* 整题可手写区域：支持 4 种纸张底纹模板 */
        .drawable-zone {{
            position: relative;
            border: 1px solid #cbd5e1;
            border-radius: 0 0 8px 8px;
            padding: 16px 16px 0 16px;
            margin-bottom: 14px;
            background-color: #fffdf9;
            background-image: radial-gradient(#d8dee9 1px, transparent 1px);
            background-size: 20px 20px;
            overflow: hidden;
        }}
        .drawable-zone.paper-lined {{
            background-color: #fffdf9;
            background-image: linear-gradient(to bottom, transparent 31px, #e2e8f0 32px);
            background-size: 100% 32px;
        }}
        .drawable-zone.paper-grid {{
            background-color: #fffdf9;
            background-image:
                linear-gradient(to right, #e5e7eb 1px, transparent 1px),
                linear-gradient(to bottom, #e5e7eb 1px, transparent 1px);
            background-size: 22px 22px;
        }}
        .drawable-zone.paper-plain {{
            background-color: #ffffff;
            background-image: none;
        }}
        .problem-body {{
            position: relative;
            z-index: 1;
            font-size: 15.5px;
            line-height: 1.9;
            pointer-events: none;
            -webkit-user-select: none;
            user-select: none;
        }}
        .problem-body p.dictation-line {{
            line-height: 2.35;
            margin: 10px 0;
        }}
        .blank-line {{
            display: inline-block;
            border-bottom: 1.6px solid #475569;
            height: 1.2em;
            vertical-align: -2px;
            margin: 0 4px;
        }}
        .blank-word {{ width: 120px; }}
        .blank-phrase {{ width: 195px; }}
        .blank-sentence {{
            display: block;
            width: 100%;
            height: 36px;
            margin: 8px 0 14px 0;
        }}
        .pos-tag {{
            font-style: italic;
            color: #64748b;
            font-size: 0.92em;
            margin: 0 2px;
        }}
        .inline-code {{
            background: #f1f5f9;
            color: #0f172a;
            padding: 1px 6px;
            border-radius: 4px;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            font-size: 0.92em;
        }}
        .img-container {{
            text-align: center;
            margin: 12px 0;
        }}
        .img-container img {{
            max-width: 92%;
            max-height: 300px;
            height: auto;
            border: 1px solid #e5e7eb;
            border-radius: 6px;
            background: #fff;
        }}
        .scratch-space {{
            height: 260px;
            transition: height 0.2s;
        }}
        .scratch-canvas {{
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            z-index: 5;
            cursor: crosshair;
            touch-action: none;
            -webkit-user-select: none;
            user-select: none;
            -webkit-touch-callout: none;
            background: transparent;
        }}

        /* 按钮区 */
        .action-bar {{
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-top: 8px;
        }}
        .btn {{
            padding: 8px 15px;
            border-radius: 6px;
            border: none;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
        }}
        .btn:hover {{ opacity: 0.92; }}
        .btn-primary {{ background: #2563eb; color: #fff; }}
        .btn-accent {{ background: #ea580c; color: #fff; }}
        .btn-secondary {{ background: #475569; color: #fff; }}
        .btn-outline {{ background: #fff; color: #2563eb; border: 1px solid #2563eb; }}
        .btn-sm {{ padding: 5px 12px; font-size: 13px; margin-top: 8px; }}

        /* 答案与变式题折叠区 */
        .hidden {{ display: none !important; }}
        .solution-panel, .var-panel {{
            margin-top: 14px;
            padding: 14px 16px;
            border-radius: 8px;
        }}
        .solution-panel {{
            background: #f8fafc;
            border-left: 4px solid #2563eb;
        }}
        .var-panel {{
            background: #fff7ed;
            border-left: 4px solid #ea580c;
        }}
        .var-header {{
            font-weight: 700;
            color: #c2410c;
            margin-bottom: 8px;
        }}
        .var-ans {{
            margin-top: 10px;
            padding-top: 10px;
            border-top: 1px dashed #fdba74;
            font-size: 14px;
        }}
        .solution-section {{ margin-bottom: 10px; font-size: 14.5px; }}
        .sec-title {{ font-weight: 700; margin-bottom: 4px; }}
        .error-title {{ color: #dc2626; }}
        .sol-title {{
            color: #1d4ed8;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            flex-wrap: wrap;
        }}
        .btn-mini-pin {{
            padding: 3px 10px;
            font-size: 12px;
            font-weight: 600;
            color: #1e3a5f;
            background: #e0f2fe;
            border: 1px solid #7dd3fc;
            border-radius: 999px;
            cursor: pointer;
        }}
        .btn-mini-pin:hover {{ background: #bae6fd; }}
        .tip-title {{ color: #d97706; }}

        /* 悬浮画中画看图窗 */
        .pin-modal {{
            position: fixed;
            top: 72px;
            right: 20px;
            width: 320px;
            max-width: calc(100vw - 24px);
            background: #ffffff;
            border: 1.5px solid #94a3b8;
            border-radius: 10px;
            box-shadow: 0 12px 32px rgba(15, 23, 42, 0.24);
            z-index: 10005;
            overflow: hidden;
        }}
        .pin-modal-header {{
            background: #1e3a5f;
            color: #ffffff;
            padding: 7px 10px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            cursor: grab;
            touch-action: none;
            user-select: none;
            -webkit-user-select: none;
        }}
        .pin-modal-header:active {{ cursor: grabbing; }}
        .pin-modal-title {{
            font-size: 12.5px;
            font-weight: 700;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .pin-modal-actions {{
            display: flex;
            align-items: center;
            gap: 4px;
            flex-shrink: 0;
        }}
        .pin-btn {{
            padding: 2px 7px;
            font-size: 12px;
            border: 1px solid rgba(255,255,255,0.28);
            border-radius: 4px;
            background: rgba(255,255,255,0.14);
            color: #fff;
            cursor: pointer;
        }}
        .pin-btn:hover {{ background: rgba(255,255,255,0.28); }}
        .pin-btn.active {{
            background: #ef4444;
            border-color: #ef4444;
        }}
        .pin-modal-body {{
            padding: 8px;
            max-height: 62vh;
            overflow: auto;
            background: #fff;
        }}
        .pin-img-wrap {{
            position: relative;
            display: block;
            width: 100%;
        }}
        .pin-img-wrap img {{
            display: block;
            width: 100%;
            height: auto;
            border-radius: 4px;
            user-select: none;
            -webkit-user-drag: none;
        }}
        .pin-svg-layer {{
            position: absolute;
            inset: 0;
            width: 100%;
            height: 100%;
            pointer-events: none;
            touch-action: none;
        }}
        .pin-svg-layer.drawing-enabled {{
            pointer-events: auto;
            cursor: crosshair;
        }}

        /* 右侧滑出式“对答案抽屉”（宽屏右侧固定、窄屏底部半屏，不挤压原题画板零错位） */
        .sol-drawer {{
            position: fixed;
            top: 0;
            right: 0;
            bottom: 0;
            width: var(--drawer-w);
            max-width: 92vw;
            background: #ffffff;
            border-left: 1.5px solid #cbd5e1;
            box-shadow: -8px 0 28px rgba(15, 23, 42, 0.16);
            z-index: 10002;
            display: flex;
            flex-direction: column;
            transform: translateX(105%);
            transition: transform 0.24s cubic-bezier(0.22, 1, 0.36, 1), width 0.2s ease;
        }}
        .sol-drawer.open {{ transform: translateX(0); }}
        .sol-drawer-header {{
            background: #1e3a5f;
            color: #ffffff;
            padding: 10px 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            flex-shrink: 0;
        }}
        .sol-drawer-title {{
            font-size: 14px;
            font-weight: 700;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .sol-drawer-actions {{
            display: flex;
            align-items: center;
            gap: 5px;
            flex-shrink: 0;
        }}
        .drawer-hdr-btn {{
            padding: 3px 8px;
            font-size: 12px;
            font-weight: 600;
            border: 1px solid rgba(255,255,255,0.28);
            border-radius: 5px;
            background: rgba(255,255,255,0.14);
            color: #fff;
            cursor: pointer;
        }}
        .drawer-hdr-btn:hover {{ background: rgba(255,255,255,0.28); }}
        .sol-drawer-tabs {{
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 8px 12px;
            background: #f8fafc;
            border-bottom: 1px solid #e2e8f0;
            flex-shrink: 0;
            overflow-x: auto;
        }}
        .drawer-tab {{
            padding: 4px 10px;
            font-size: 12.5px;
            font-weight: 600;
            color: #475569;
            background: #fff;
            border: 1px solid #cbd5e1;
            border-radius: 999px;
            cursor: pointer;
            white-space: nowrap;
        }}
        .drawer-tab:hover {{ background: #e2e8f0; }}
        .drawer-tab.active {{
            background: #2563eb;
            color: #fff;
            border-color: #2563eb;
        }}
        .sol-drawer-body {{
            flex: 1 1 auto;
            overflow-y: auto;
            padding: 14px 16px 24px 16px;
            -webkit-overflow-scrolling: touch;
        }}
        .sol-drawer-body .solution-panel {{
            margin-top: 0;
            padding: 0;
            background: transparent;
            border-left: none;
        }}
        .sol-drawer-body .solution-section {{
            background: #f8fafc;
            border-left: 4px solid #2563eb;
            border-radius: 8px;
            padding: 11px 13px;
            margin-bottom: 12px;
        }}
        .sol-drawer-body .solution-section[data-sec="error"] {{
            background: #fef2f2;
            border-left-color: #dc2626;
        }}
        .sol-drawer-body .solution-section[data-sec="tip"] {{
            background: #fffbeb;
            border-left-color: #d97706;
        }}
        .sol-drawer-footer {{
            padding: 9px 14px;
            background: #f8fafc;
            border-top: 1px solid #e2e8f0;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            flex-shrink: 0;
        }}
        .drawer-foot-btn {{
            flex: 1;
            padding: 7px 10px;
            font-size: 13px;
            font-weight: 600;
            border-radius: 7px;
            cursor: pointer;
            border: 1px solid #cbd5e1;
            background: #fff;
            color: #334155;
        }}
        .btn-redpen {{
            background: #fef2f2;
            color: #b91c1c;
            border-color: #fca5a5;
        }}
        .btn-redpen:hover {{ background: #fee2e2; }}
        .btn-drawer-mastery.is-done {{
            background: #16a34a;
            color: #fff;
            border-color: #16a34a;
        }}
        @media (min-width: 900px) {{
            body.drawer-open .page-container {{
                margin-left: max(12px, calc((100vw - var(--drawer-w) - 920px) / 2));
                margin-right: auto;
            }}
            body.drawer-open .problem-card.fullscreen-mode {{
                padding-left: max(12px, calc((100% - var(--drawer-w) - 838px) / 2));
                padding-right: max(12px, calc(100% - 838px - max(12px, (100% - var(--drawer-w) - 838px) / 2)));
            }}
        }}
        @media (max-width: 768px) {{
            .sol-drawer {{
                top: auto;
                left: 0;
                right: 0;
                bottom: 0;
                width: 100% !important;
                max-width: 100%;
                height: var(--drawer-h);
                border-left: none;
                border-top: 2px solid #94a3b8;
                border-radius: 14px 14px 0 0;
                box-shadow: 0 -8px 28px rgba(15, 23, 42, 0.20);
                transform: translateY(105%);
            }}
            .sol-drawer.open {{ transform: translateY(0); }}
            body.drawer-open {{ padding-bottom: 56vh; }}
        }}
        .sec-content {{ padding-left: 6px; }}
        p {{ margin: 4px 0; }}
        li {{ margin-left: 18px; }}

        .single-nav {{
            display: flex;
            flex-wrap: wrap;
            justify-content: center;
            align-items: center;
            gap: 12px;
            margin-top: 16px;
            padding: 12px;
            background: #f8fafc;
            border-radius: 8px;
        }}

        @media print {{
            body {{ background: #fff; padding: 0; }}
            .page-container {{ box-shadow: none; padding: 0; max-width: 100%; }}
            .no-print {{ display: none !important; }}
            .solution-panel {{ display: block !important; }}
            .drawable-zone {{ border: none; background: #fff; }}
        }}
    </style>
</head>
<body>
    <div class="page-container">
        <div class="top-nav no-print">
            <a href="../index.html" class="home-link" id="home-link">⬅️ 返回错题本目录</a>
            <span class="sync-badge" id="sync-mode-badge"></span>
        </div>

        <div class="exam-title">无纸化错题重做本 · {date_label}</div>
        <div class="exam-subtitle">{subtitle_text}</div>

        <!-- 顶部交互控制栏 -->
        <div class="control-bar no-print">
            <div class="filter-group">
                <select class="filter-select" id="filter-subject" onchange="applyFilters()">
                    <option value="ALL">全部科目</option>
                    {subj_options}
                </select>
                <select class="filter-select" id="filter-error" onchange="applyFilters()">
                    <option value="ALL">全部错因</option>
                    {err_options}
                </select>
                <label style="font-size:13px; color:#475569; cursor:pointer; display:flex; align-items:center; gap:4px;">
                    <input type="checkbox" id="hide-mastered" onchange="applyFilters()"> 隐藏已掌握
                </label>
                <button class="palm-btn" id="palm-btn" onclick="togglePalmRejection()" title="开启后仅 Apple Pencil 可写字，手掌/手指防误触且可滑屏">
                    🖐️ 防误触：关
                </button>
                <button class="palm-btn" id="paper-btn" onclick="cyclePaperTemplate()" title="切换纸张底纹：点阵 / 横线 / 方格 / 纯白">
                    📄 纸张：点阵
                </button>
            </div>
            <div class="mode-group">
                <span class="progress-pill" id="progress-text">已掌握 0 / {len(mistakes)}</span>
                <button class="btn btn-secondary" style="padding:6px 12px; font-size:13px;" id="mode-btn" onclick="toggleFocusMode()">🎯 单题专注模式</button>
            </div>
        </div>

        <!-- 试题列表 -->
        <div id="problems-container">
            {"".join(cards_html)}
        </div>

        <!-- 单题专注模式底部导航 -->
        <div class="single-nav hidden no-print" id="single-nav">
            <button class="btn btn-outline" onclick="prevCard()">⬅️ 上一题</button>
            <span id="single-indicator" style="font-size:14px; font-weight:600; color:#334155;">1 / {len(mistakes)}</span>
            <button class="btn btn-outline" onclick="nextCard()">下一题 ➡️</button>
            <button class="btn btn-accent" onclick="randomCard()">🎲 随机抽一题</button>
        </div>
    </div>

    <!-- 无感悬浮保存提示（绝不撑开或抖动页面） -->
    <div class="save-toast no-print" id="save-toast">✓ 已保存</div>

    <!-- 悬浮“画中画”看图模态框（可拖动、缩放、临时画辅助线） -->
    <div class="pin-modal hidden no-print" id="pin-figure-modal">
        <div class="pin-modal-header" id="pin-modal-header">
            <span class="pin-modal-title" id="pin-modal-title">📌 悬浮配图</span>
            <div class="pin-modal-actions">
                <button class="pin-btn" onclick="resizePinFigure(-50)" title="缩小配图">➖</button>
                <button class="pin-btn" onclick="resizePinFigure(50)" title="放大配图">➕</button>
                <button class="pin-btn" id="pin-draw-btn" onclick="togglePinDraw()" title="在浮窗图上临时标辅助线">✏️</button>
                <button class="pin-btn" onclick="clearPinDraw()" title="清空临时标注">🗑️</button>
                <button class="pin-btn" onclick="closePinFigure()" title="关闭浮窗">✖️</button>
            </div>
        </div>
        <div class="pin-modal-body" id="pin-modal-body">
            <div class="pin-img-wrap" id="pin-img-wrap">
                <img id="pin-modal-img" src="" alt="悬浮配图" draggable="false" />
                <svg class="pin-svg-layer" id="pin-fig-svg"></svg>
            </div>
        </div>
    </div>

    <!-- 右侧滑出式“对答案抽屉”（宽屏右侧固定、窄屏底部半屏，不挤压原题画板零错位） -->
    <aside class="sol-drawer no-print" id="solution-drawer" aria-hidden="true">
        <div class="sol-drawer-header">
            <span class="sol-drawer-title" id="sol-drawer-title">📋 错因与标准解析</span>
            <div class="sol-drawer-actions">
                <button class="drawer-hdr-btn hidden" id="drawer-pin-btn" onclick="openDrawerFigure()" title="浮窗对照原图">📌 原图</button>
                <button class="drawer-hdr-btn" id="drawer-size-btn" onclick="cycleDrawerWidth()" title="切换抽屉大小">↔️</button>
                <button class="drawer-hdr-btn" onclick="closeSolutionDrawer()" title="关闭解析抽屉 (Esc)">✖️</button>
            </div>
        </div>
        <div class="sol-drawer-tabs" id="sol-drawer-tabs">
            <button class="drawer-tab active" data-tab="all" onclick="setDrawerTab('all', this)">全部</button>
            <button class="drawer-tab" data-tab="error" onclick="setDrawerTab('error', this)">错因复盘</button>
            <button class="drawer-tab" data-tab="sol" onclick="setDrawerTab('sol', this)">标准解析</button>
            <button class="drawer-tab" data-tab="tip" id="drawer-tab-tip" onclick="setDrawerTab('tip', this)">秒杀技巧</button>
        </div>
        <div class="sol-drawer-body" id="sol-drawer-body"></div>
        <div class="sol-drawer-footer">
            <button class="drawer-foot-btn btn-redpen" onclick="quickRedPenFromDrawer()">🔴 切红笔订正</button>
            <button class="drawer-foot-btn btn-drawer-mastery" id="drawer-mastery-btn" onclick="toggleMasteryFromDrawer()">⬜ 标记已掌握</button>
        </div>
    </aside>

    <script>
        const EXAM_NAME = "{exam_name}";
        const STORAGE_KEY = "mistake_mastery_v2";
        const LEGACY_STORAGE_KEY = "{storage_key}";
        const IS_HTTP_SERVER = window.location.protocol.startsWith('http');
        const IS_LAN_SERVER = IS_HTTP_SERVER && window.location.port === '8080';
        const IS_IPAD = /iPad|Macintosh/i.test(navigator.userAgent) && navigator.maxTouchPoints > 1;
        let palmRejection = IS_IPAD;
        let masteryMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || localStorage.getItem(LEGACY_STORAGE_KEY) || "{{}}");
        let serverStrokes = {{}};
        let focusMode = false;
        let currentVisibleIdx = 0;
        const canvasStates = {{}};
        const savedPenColor = localStorage.getItem('pen_pref_color') || '#1e293b';
        const savedPenSize = parseFloat(localStorage.getItem('pen_pref_size') || '2.0');

        if (IS_LAN_SERVER) {{
            document.getElementById('home-link').style.display = 'inline-block';
            document.getElementById('sync-mode-badge').textContent = '🟢 局域网同步已连接（整题批注自动保存至电脑）';
        }} else if (IS_HTTP_SERVER) {{
            document.getElementById('home-link').style.display = 'inline-block';
            document.getElementById('sync-mode-badge').textContent = '☁️ 云端离线模式（笔迹自动保存于本机 iPad）';
        }} else {{
            document.getElementById('sync-mode-badge').textContent = '💾 本地浏览器存储模式';
        }}

        function updatePalmUI() {{
            const btn = document.getElementById('palm-btn');
            if (palmRejection) {{
                btn.classList.add('active');
                btn.textContent = '🖊️ 防误触：开 (仅笔书写)';
            }} else {{
                btn.classList.remove('active');
                btn.textContent = '🖐️ 防误触：关 (手/鼠可写)';
            }}
            document.querySelectorAll('.scratch-canvas').forEach(c => {{
                c.style.touchAction = palmRejection ? 'pan-x pan-y pinch-zoom' : 'pinch-zoom';
            }});
        }}

        const PAPER_TEMPLATES = [
            {{ cls: '', label: '📄 纸张：点阵' }},
            {{ cls: 'paper-lined', label: '📄 纸张：横线' }},
            {{ cls: 'paper-grid', label: '📄 纸张：方格' }},
            {{ cls: 'paper-plain', label: '📄 纸张：纯白' }}
        ];
        let paperIdx = parseInt(localStorage.getItem('paper_template_idx') || '0', 10) % PAPER_TEMPLATES.length;

        function applyPaperTemplate() {{
            const tpl = PAPER_TEMPLATES[paperIdx];
            const btn = document.getElementById('paper-btn');
            if (btn) btn.textContent = tpl.label;
            document.querySelectorAll('.drawable-zone').forEach(z => {{
                z.classList.remove('paper-lined', 'paper-grid', 'paper-plain');
                if (tpl.cls) z.classList.add(tpl.cls);
            }});
        }}

        function cyclePaperTemplate() {{
            paperIdx = (paperIdx + 1) % PAPER_TEMPLATES.length;
            localStorage.setItem('paper_template_idx', String(paperIdx));
            applyPaperTemplate();
        }}

        function togglePalmRejection() {{
            palmRejection = !palmRejection;
            updatePalmUI();
        }}

        function getStrokeStorageKey(id) {{
            return `stroke_v2_${{id}}`;
        }}

        async function loadServerData() {{
            if (!IS_LAN_SERVER) return;
            try {{
                const [sRes, mRes] = await Promise.all([
                    fetch(`/api/strokes?exam=shared`),
                    fetch(`/api/mastery?exam=shared`)
                ]);
                if (sRes.ok) serverStrokes = await sRes.json();
                if (mRes.ok) {{
                    const mData = await mRes.json();
                    if (Object.keys(mData).length > 0) {{
                        masteryMap = {{ ...masteryMap, ...mData }};
                        localStorage.setItem(STORAGE_KEY, JSON.stringify(masteryMap));
                    }}
                }}
            }} catch (e) {{
                console.warn('Server sync load failed, fallback to localStorage', e);
            }}
        }}

        let toastTimer = null;
        function showSaveToast(msg) {{
            const el = document.getElementById('save-toast');
            if (!el) return;
            el.textContent = msg;
            el.classList.add('show');
            if (toastTimer) clearTimeout(toastTimer);
            toastTimer = setTimeout(() => el.classList.remove('show'), 1100);
        }}

        function saveStrokeNow(idx, silent) {{
            const st = canvasStates[idx];
            if (!st) return;
            if (st.saveTimer) {{ clearTimeout(st.saveTimer); st.saveTimer = null; }}
            const svg = document.getElementById('canvas-' + idx);
            if (!svg) return;
            const id = svg.dataset.id;
            const payload = JSON.stringify({{ v: 2, strokes: st.strokes }});

            try {{
                if (st.strokes.length > 0) {{
                    localStorage.setItem(getStrokeStorageKey(id), payload);
                }} else {{
                    localStorage.removeItem(getStrokeStorageKey(id));
                }}
            }} catch (e) {{}}

            if (IS_LAN_SERVER) {{
                fetch('/api/save_stroke', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ exam: 'shared', id, dataUrl: st.strokes.length > 0 ? payload : '' }}),
                    keepalive: true
                }}).then(r => {{
                    if (r.ok && !silent) showSaveToast('✓ 矢量笔迹已同步电脑');
                }}).catch(() => {{}});
            }} else if (!silent) {{
                showSaveToast('✓ 矢量笔迹已保存');
            }}
        }}

        function flushAllSaves() {{
            Object.keys(canvasStates).forEach(idx => {{
                if (canvasStates[idx] && canvasStates[idx].saveTimer) {{
                    saveStrokeNow(idx, true);
                }}
            }});
        }}

        window.addEventListener('pagehide', flushAllSaves);
        document.addEventListener('visibilitychange', () => {{
            if (document.hidden) flushAllSaves();
        }});

        function scheduleSaveStroke(idx) {{
            const st = canvasStates[idx];
            if (!st) return;
            if (st.saveTimer) clearTimeout(st.saveTimer);
            st.saveTimer = setTimeout(() => saveStrokeNow(idx, false), 900);
        }}

        const SVG_NS = 'http://www.w3.org/2000/svg';

        function buildSmoothPathD(pts) {{
            if (!pts || pts.length === 0) return '';
            if (pts.length === 1) {{
                const p = pts[0];
                return `M ${{p.x.toFixed(1)}} ${{p.y.toFixed(1)}} L ${{(p.x + 0.1).toFixed(1)}} ${{(p.y + 0.1).toFixed(1)}}`;
            }}
            let d = `M ${{pts[0].x.toFixed(1)}} ${{pts[0].y.toFixed(1)}}`;
            for (let i = 1; i < pts.length - 1; i++) {{
                const midX = (pts[i].x + pts[i + 1].x) * 0.5;
                const midY = (pts[i].y + pts[i + 1].y) * 0.5;
                d += ` Q ${{pts[i].x.toFixed(1)}} ${{pts[i].y.toFixed(1)}} ${{midX.toFixed(1)}} ${{midY.toFixed(1)}}`;
            }}
            const last = pts[pts.length - 1];
            d += ` L ${{last.x.toFixed(1)}} ${{last.y.toFixed(1)}}`;
            return d;
        }}

        function createStrokePathEl(stroke) {{
            const path = document.createElementNS(SVG_NS, 'path');
            path.setAttribute('d', buildSmoothPathD(stroke.points));
            path.setAttribute('fill', 'none');
            path.setAttribute('stroke-linecap', 'round');
            path.setAttribute('stroke-linejoin', 'round');
            if (stroke.highlighter) {{
                path.setAttribute('stroke', 'rgba(253, 224, 71, 0.48)');
                path.setAttribute('stroke-width', '16');
                path.style.mixBlendMode = 'multiply';
            }} else {{
                path.setAttribute('stroke', stroke.color || '#1e293b');
                path.setAttribute('stroke-width', String(stroke.width || 2.0));
            }}
            return path;
        }}

        function pointInPolygon(pt, poly) {{
            let inside = false;
            for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {{
                const xi = poly[i].x, yi = poly[i].y;
                const xj = poly[j].x, yj = poly[j].y;
                const intersect = ((yi > pt.y) !== (yj > pt.y)) &&
                    (pt.x < (xj - xi) * (pt.y - yi) / ((yj - yi) || 1e-6) + xi);
                if (intersect) inside = !inside;
            }}
            return inside;
        }}

        function strokeIntersectsPoint(stroke, x, y, radius) {{
            const pts = stroke.points;
            if (!pts) return false;
            const r2 = radius * radius;
            for (let i = 0; i < pts.length; i++) {{
                const dx = pts[i].x - x;
                const dy = pts[i].y - y;
                if (dx * dx + dy * dy <= r2) return true;
            }}
            return false;
        }}

        function getStrokesBBox(strokes, indices) {{
            let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
            for (const i of indices) {{
                const pts = strokes[i] && strokes[i].points;
                if (!pts) continue;
                for (const p of pts) {{
                    if (p.x < minX) minX = p.x;
                    if (p.y < minY) minY = p.y;
                    if (p.x > maxX) maxX = p.x;
                    if (p.y > maxY) maxY = p.y;
                }}
            }}
            if (minX === Infinity) return null;
            return {{ minX: minX - 8, minY: minY - 8, maxX: maxX + 8, maxY: maxY + 8 }};
        }}

        function isScribbleGesture(pts) {{
            if (!pts || pts.length < 18) return false;
            let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
            let totalLen = 0, reversals = 0;
            let prevVec = null;
            let anchor = pts[0];
            for (let i = 1; i < pts.length; i++) {{
                const p = pts[i];
                if (p.x < minX) minX = p.x;
                if (p.y < minY) minY = p.y;
                if (p.x > maxX) maxX = p.x;
                if (p.y > maxY) maxY = p.y;
                totalLen += Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y);

                const dx = p.x - anchor.x, dy = p.y - anchor.y;
                const segLen = Math.hypot(dx, dy);
                // 过滤连笔小折角，仅统计长度 >= 10px 且接近 180° 往返折返（夹角 > 133°）的来回涂抹
                if (segLen >= 10) {{
                    const vx = dx / segLen, vy = dy / segLen;
                    if (prevVec && (vx * prevVec.x + vy * prevVec.y) < -0.68) {{
                        reversals++;
                    }}
                    prevVec = {{ x: vx, y: vy }};
                    anchor = p;
                }}
            }}
            const diag = Math.hypot(maxX - minX, maxY - minY);
            // 需满足：至少 6 次大幅来回折返 + 涂抹尺寸足够 + 路径总长高度密集折叠（避免连笔汉字误触发）
            return reversals >= 6 && diag >= 26 && totalLen > diag * 3.8;
        }}

        function strokesOverlapScribble(targetStroke, scribblePts) {{
            let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
            for (const p of scribblePts) {{
                if (p.x < minX) minX = p.x;
                if (p.y < minY) minY = p.y;
                if (p.x > maxX) maxX = p.x;
                if (p.y > maxY) maxY = p.y;
            }}
            minX -= 5; minY -= 5; maxX += 5; maxY += 5;
            for (const tp of targetStroke.points) {{
                if (tp.x >= minX && tp.x <= maxX && tp.y >= minY && tp.y <= maxY) {{
                    for (let j = 0; j < scribblePts.length; j += 2) {{
                        if (Math.hypot(tp.x - scribblePts[j].x, tp.y - scribblePts[j].y) <= 8) return true;
                    }}
                }}
            }}
            return false;
        }}

        function snapEndpoint(startPt, endPt) {{
            const dx = endPt.x - startPt.x;
            const dy = endPt.y - startPt.y;
            const angle = Math.atan2(Math.abs(dy), Math.abs(dx)) * 180 / Math.PI;
            if (angle < 7) return {{ x: endPt.x, y: startPt.y }};
            if (angle > 83) return {{ x: startPt.x, y: endPt.y }};
            return {{ x: endPt.x, y: endPt.y }};
        }}

        function redrawCanvas(idx) {{
            const svg = document.getElementById('canvas-' + idx);
            const st = canvasStates[idx];
            if (!svg || !st) return;

            while (svg.firstChild) svg.removeChild(svg.firstChild);

            // 向后兼容旧版位图笔迹
            if (st.legacyImgUrl) {{
                const imgEl = document.createElementNS(SVG_NS, 'image');
                imgEl.setAttribute('href', st.legacyImgUrl);
                imgEl.setAttribute('x', '0');
                imgEl.setAttribute('y', '0');
                imgEl.setAttribute('width', '100%');
                imgEl.setAttribute('height', '100%');
                imgEl.setAttribute('preserveAspectRatio', 'none');
                svg.appendChild(imgEl);
            }}

            const hlGroup = document.createElementNS(SVG_NS, 'g');
            const inkGroup = document.createElementNS(SVG_NS, 'g');
            for (const stroke of st.strokes) {{
                const el = createStrokePathEl(stroke);
                if (stroke.highlighter) hlGroup.appendChild(el);
                else inkGroup.appendChild(el);
            }}
            svg.appendChild(hlGroup);
            svg.appendChild(inkGroup);
            st.hlGroup = hlGroup;
            st.inkGroup = inkGroup;

            // 若当前有套索选中的笔迹，绘制蓝色虚线选框
            if (st.selectedIndices && st.selectedIndices.length > 0) {{
                const box = getStrokesBBox(st.strokes, st.selectedIndices);
                if (box) {{
                    const rectEl = document.createElementNS(SVG_NS, 'rect');
                    rectEl.setAttribute('x', box.minX.toFixed(1));
                    rectEl.setAttribute('y', box.minY.toFixed(1));
                    rectEl.setAttribute('width', (box.maxX - box.minX).toFixed(1));
                    rectEl.setAttribute('height', (box.maxY - box.minY).toFixed(1));
                    rectEl.setAttribute('rx', '6');
                    rectEl.setAttribute('fill', 'rgba(37, 99, 235, 0.08)');
                    rectEl.setAttribute('stroke', '#2563eb');
                    rectEl.setAttribute('stroke-width', '1.6');
                    rectEl.setAttribute('stroke-dasharray', '6 4');
                    svg.appendChild(rectEl);
                    st.moveBox = box;
                }}
            }} else {{
                st.moveBox = null;
            }}
        }}

        function syncCanvasSize(idx) {{
            const zone = document.getElementById('zone-' + idx);
            const svg = document.getElementById('canvas-' + idx);
            if (!zone || !svg) return;
            const rect = zone.getBoundingClientRect();
            if (rect.width <= 0 || rect.height <= 0) return;
            svg.setAttribute('viewBox', `0 0 ${{rect.width.toFixed(1)}} ${{rect.height.toFixed(1)}}`);
        }}

        function initCanvases() {{
            document.querySelectorAll('.scratch-canvas').forEach(svg => {{
                const idx = svg.id.replace('canvas-', '');
                const id = svg.dataset.id;
                const zone = document.getElementById('zone-' + idx);

                canvasStates[idx] = {{
                    drawing: false,
                    color: savedPenColor,
                    baseWidth: savedPenSize,
                    eraser: false,
                    highlighter: false,
                    lassoErase: false,
                    lassoMove: false,
                    lassoPoints: [],
                    lassoEl: null,
                    selectedIndices: [],
                    moveBox: null,
                    draggingSelection: false,
                    dragLastPt: null,
                    erasedInDrag: false,
                    holdTimer: null,
                    isSnappedLine: false,
                    strokes: [],
                    undoStack: [],
                    redoStack: [],
                    currentStroke: null,
                    activePathEl: null,
                    legacyImgUrl: null,
                    hlGroup: null,
                    inkGroup: null,
                    saveTimer: null
                }};

                // 恢复用户偏好的画笔颜色和粗细高亮
                const toolbar = zone.previousElementSibling;
                if (toolbar && toolbar.classList.contains('scratchpad-toolbar')) {{
                    toolbar.querySelectorAll('.pen-btn').forEach(b => {{
                        b.classList.toggle('active', b.dataset.color === savedPenColor);
                    }});
                    toolbar.querySelectorAll('.size-btn').forEach(b => {{
                        b.classList.toggle('active', parseFloat(b.dataset.size) === savedPenSize);
                    }});
                }}

                syncCanvasSize(idx);

                const savedRaw = (IS_LAN_SERVER && serverStrokes[id]) ? serverStrokes[id] : localStorage.getItem(getStrokeStorageKey(id));
                if (savedRaw) {{
                    if (savedRaw.startsWith('data:image/')) {{
                        canvasStates[idx].legacyImgUrl = savedRaw;
                    }} else {{
                        try {{
                            const parsed = JSON.parse(savedRaw);
                            if (parsed && Array.isArray(parsed.strokes)) {{
                                canvasStates[idx].strokes = parsed.strokes;
                            }}
                        }} catch (e) {{}}
                    }}
                }}
                redrawCanvas(idx);

                if (window.ResizeObserver) {{
                    new ResizeObserver(() => syncCanvasSize(idx)).observe(zone);
                }}

                // 双指轻点撤销 / 三指轻点重做 + 防双指缩放误画
                let tapFingers = 0, tapTime = 0, tapMoved = false, tapStartPts = [];

                svg.addEventListener('touchstart', (e) => {{
                    if (e.touches && e.touches.length >= 2) {{
                        const st = canvasStates[idx];
                        if (st && st.drawing) {{
                            if (st.holdTimer) clearTimeout(st.holdTimer);
                            st.drawing = false;
                            st.currentStroke = null;
                            st.activePathEl = null;
                            if (st.lassoEl) {{ st.lassoEl.remove(); st.lassoEl = null; }}
                        }}
                        tapFingers = Math.max(tapFingers, e.touches.length);
                        tapTime = performance.now();
                        tapMoved = false;
                        tapStartPts = Array.from(e.touches).map(t => ({{ x: t.clientX, y: t.clientY }}));
                        return;
                    }}
                    if (palmRejection && e.touches && e.touches[0] && e.touches[0].touchType === 'stylus') {{
                        e.preventDefault();
                    }}
                }}, {{ passive: false }});

                svg.addEventListener('touchmove', (e) => {{
                    if (e.touches && e.touches.length >= 2) {{
                        for (let i = 0; i < Math.min(e.touches.length, tapStartPts.length); i++) {{
                            if (Math.hypot(e.touches[i].clientX - tapStartPts[i].x, e.touches[i].clientY - tapStartPts[i].y) > 12) {{
                                tapMoved = true;
                            }}
                        }}
                        return;
                    }}
                    if (palmRejection && e.touches && e.touches[0] && e.touches[0].touchType === 'stylus') {{
                        e.preventDefault();
                    }}
                }}, {{ passive: false }});

                svg.addEventListener('touchend', (e) => {{
                    if (tapFingers >= 2 && (!e.touches || e.touches.length === 0)) {{
                        const dt = performance.now() - tapTime;
                        if (!tapMoved && dt < 280) {{
                            if (tapFingers === 2) {{
                                undoCanvas(idx);
                                showSaveToast('↩️ 双指撤销');
                            }} else if (tapFingers >= 3) {{
                                redoCanvas(idx);
                                showSaveToast('↪️ 三指重做');
                            }}
                        }}
                        tapFingers = 0;
                        tapMoved = false;
                    }}
                }});

                function getSvgPoint(ev) {{
                    const rect = svg.getBoundingClientRect();
                    const vb = svg.viewBox.baseVal;
                    const scaleX = (vb && vb.width > 0) ? (vb.width / rect.width) : 1;
                    const scaleY = (vb && vb.height > 0) ? (vb.height / rect.height) : 1;
                    return {{
                        x: (ev.clientX - rect.left) * scaleX,
                        y: (ev.clientY - rect.top) * scaleY
                    }};
                }}

                svg.addEventListener('pointerdown', (e) => {{
                    if (e.pointerType === 'pen' && !palmRejection) {{
                        palmRejection = true;
                        updatePalmUI();
                    }}
                    if (palmRejection && e.pointerType === 'touch') return;
                    if (!e.isPrimary) return;

                    e.preventDefault();
                    try {{ svg.setPointerCapture(e.pointerId); }} catch (err) {{}}
                    const st = canvasStates[idx];
                    st.drawing = true;
                    const pt = getSvgPoint(e);

                    if (st.lassoMove) {{
                        // 若点在已选中的蓝色虚线框内，则进入拖动搬移模式
                        if (st.moveBox && pt.x >= st.moveBox.minX && pt.x <= st.moveBox.maxX && pt.y >= st.moveBox.minY && pt.y <= st.moveBox.maxY) {{
                            st.draggingSelection = true;
                            st.dragLastPt = pt;
                            // 深拷贝一次待撤销快照
                            st.undoStack.push(st.strokes.map(s => ({{ ...s, points: s.points.map(p => ({{ ...p }})) }})));
                            st.redoStack = [];
                            return;
                        }}
                        // 否则重新开始圈选
                        st.selectedIndices = [];
                        st.moveBox = null;
                        redrawCanvas(idx);
                        st.lassoPoints = [pt];
                        const poly = document.createElementNS(SVG_NS, 'polygon');
                        poly.setAttribute('fill', 'rgba(37, 99, 235, 0.10)');
                        poly.setAttribute('stroke', '#2563eb');
                        poly.setAttribute('stroke-width', '1.8');
                        poly.setAttribute('stroke-dasharray', '6 4');
                        svg.appendChild(poly);
                        st.lassoEl = poly;
                        return;
                    }}

                    if (st.lassoErase) {{
                        st.lassoPoints = [pt];
                        const poly = document.createElementNS(SVG_NS, 'polygon');
                        poly.setAttribute('fill', 'rgba(239, 68, 68, 0.12)');
                        poly.setAttribute('stroke', '#ef4444');
                        poly.setAttribute('stroke-width', '1.8');
                        poly.setAttribute('stroke-dasharray', '6 4');
                        svg.appendChild(poly);
                        st.lassoEl = poly;
                        return;
                    }}

                    if (st.eraser) {{
                        st.erasedInDrag = false;
                        const beforeLen = st.strokes.length;
                        const remaining = st.strokes.filter(s => !strokeIntersectsPoint(s, pt.x, pt.y, 14));
                        if (remaining.length !== beforeLen) {{
                            st.undoStack.push(st.strokes.slice());
                            st.redoStack = [];
                            st.strokes = remaining;
                            st.erasedInDrag = true;
                            redrawCanvas(idx);
                        }}
                        return;
                    }}

                    st.undoStack.push(st.strokes.slice());
                    if (st.undoStack.length > 40) st.undoStack.shift();
                    st.redoStack = [];

                    const pWidth = (e.pressure > 0 && e.pressure !== 0.5)
                        ? +(st.baseWidth * (0.7 + e.pressure * 0.65)).toFixed(2)
                        : st.baseWidth;
                    const stroke = {{
                        color: st.color,
                        width: pWidth,
                        highlighter: st.highlighter,
                        points: [pt]
                    }};
                    st.isSnappedLine = false;
                    if (st.holdTimer) clearTimeout(st.holdTimer);
                    st.currentStroke = stroke;
                    st.strokes.push(stroke);

                    const pathEl = createStrokePathEl(stroke);
                    if (stroke.highlighter) st.hlGroup.appendChild(pathEl);
                    else st.inkGroup.appendChild(pathEl);
                    st.activePathEl = pathEl;
                }});

                svg.addEventListener('pointermove', (e) => {{
                    const st = canvasStates[idx];
                    if (!st.drawing) return;
                    if (palmRejection && e.pointerType === 'touch') return;
                    if (!e.isPrimary) return;
                    e.preventDefault();

                    const events = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];

                    if (st.lassoMove) {{
                        const pt = getSvgPoint(e);
                        if (st.draggingSelection && st.dragLastPt) {{
                            const dx = pt.x - st.dragLastPt.x;
                            const dy = pt.y - st.dragLastPt.y;
                            st.dragLastPt = pt;
                            for (const si of st.selectedIndices) {{
                                for (const p of st.strokes[si].points) {{
                                    p.x += dx;
                                    p.y += dy;
                                }}
                            }}
                            redrawCanvas(idx);
                            return;
                        }}
                        const lp = st.lassoPoints;
                        const prev = lp[lp.length - 1];
                        if (prev && Math.hypot(pt.x - prev.x, pt.y - prev.y) < 2.5) return;
                        lp.push(pt);
                        if (st.lassoEl) {{
                            st.lassoEl.setAttribute('points', lp.map(p => `${{p.x.toFixed(1)}},${{p.y.toFixed(1)}}`).join(' '));
                        }}
                        return;
                    }}

                    if (st.lassoErase) {{
                        const pt = getSvgPoint(e);
                        const lp = st.lassoPoints;
                        const prev = lp[lp.length - 1];
                        if (prev && Math.hypot(pt.x - prev.x, pt.y - prev.y) < 2.5) return;
                        lp.push(pt);
                        if (st.lassoEl) {{
                            st.lassoEl.setAttribute('points', lp.map(p => `${{p.x.toFixed(1)}},${{p.y.toFixed(1)}}`).join(' '));
                        }}
                        return;
                    }}

                    if (st.eraser) {{
                        for (const ev of events) {{
                            const pt = getSvgPoint(ev);
                            const beforeLen = st.strokes.length;
                            const remaining = st.strokes.filter(s => !strokeIntersectsPoint(s, pt.x, pt.y, 14));
                            if (remaining.length !== beforeLen) {{
                                if (!st.erasedInDrag) {{
                                    st.undoStack.push(st.strokes.slice());
                                    st.redoStack = [];
                                    st.erasedInDrag = true;
                                }}
                                st.strokes = remaining;
                                redrawCanvas(idx);
                            }}
                        }}
                        return;
                    }}

                    if (!st.currentStroke || !st.activePathEl) return;
                    const pts = st.currentStroke.points;

                    // 若已触发“停顿拉直”，继续移动则实时调整直线终点
                    if (st.isSnappedLine) {{
                        const pt = getSvgPoint(e);
                        const endSnapped = snapEndpoint(pts[0], pt);
                        st.currentStroke.points = [pts[0], endSnapped];
                        st.activePathEl.setAttribute('d', buildSmoothPathD(st.currentStroke.points));
                        return;
                    }}

                    let added = false;
                    let movedDist = 0;
                    for (const ev of events) {{
                        const pt = getSvgPoint(ev);
                        const prev = pts[pts.length - 1];
                        const d = Math.hypot(pt.x - prev.x, pt.y - prev.y);
                        if (d < 1.0) continue;
                        movedDist += d;
                        pts.push(pt);
                        added = true;
                    }}
                    if (added) {{
                        st.activePathEl.setAttribute('d', buildSmoothPathD(pts));
                        // 重置“画线停顿 420ms 自动拉直”定时器
                        if (movedDist > 2.5) {{
                            if (st.holdTimer) clearTimeout(st.holdTimer);
                            st.holdTimer = setTimeout(() => {{
                                if (!st.drawing || !st.currentStroke || st.isSnappedLine) return;
                                const curPts = st.currentStroke.points;
                                if (curPts.length < 4) return;
                                const startP = curPts[0];
                                const endP = curPts[curPts.length - 1];
                                const direct = Math.hypot(endP.x - startP.x, endP.y - startP.y);
                                if (direct < 28) return;
                                let pathLen = 0;
                                for (let k = 1; k < curPts.length; k++) {{
                                    pathLen += Math.hypot(curPts[k].x - curPts[k - 1].x, curPts[k].y - curPts[k - 1].y);
                                }}
                                if (pathLen / direct < 1.32) {{
                                    st.isSnappedLine = true;
                                    const snappedEnd = snapEndpoint(startP, endP);
                                    st.currentStroke.points = [startP, snappedEnd];
                                    st.activePathEl.setAttribute('d', buildSmoothPathD(st.currentStroke.points));
                                    showSaveToast('📏 已自动拉直');
                                }}
                            }}, 420);
                        }}
                    }}
                }});

                const stopDraw = () => {{
                    const st = canvasStates[idx];
                    if (!st.drawing) return;
                    st.drawing = false;
                    if (st.holdTimer) {{ clearTimeout(st.holdTimer); st.holdTimer = null; }}

                    if (st.lassoMove) {{
                        if (st.draggingSelection) {{
                            st.draggingSelection = false;
                            st.dragLastPt = null;
                            scheduleSaveStroke(idx);
                            return;
                        }}
                        if (st.lassoEl) {{ st.lassoEl.remove(); st.lassoEl = null; }}
                        if (st.lassoPoints && st.lassoPoints.length >= 3) {{
                            const poly = st.lassoPoints;
                            const hit = [];
                            st.strokes.forEach((s, i) => {{
                                if (s.points && s.points.some(p => pointInPolygon(p, poly))) hit.push(i);
                            }});
                            st.selectedIndices = hit;
                            redrawCanvas(idx);
                            if (hit.length > 0) showSaveToast(`🧲 已选中 ${{hit.length}} 笔，拖动蓝框即可移动`);
                        }}
                        st.lassoPoints = [];
                        return;
                    }}

                    if (st.lassoErase) {{
                        if (st.lassoEl) {{ st.lassoEl.remove(); st.lassoEl = null; }}
                        if (st.lassoPoints && st.lassoPoints.length >= 3) {{
                            const poly = st.lassoPoints;
                            const remaining = st.strokes.filter(s => !s.points.some(p => pointInPolygon(p, poly)));
                            if (remaining.length !== st.strokes.length) {{
                                st.undoStack.push(st.strokes.slice());
                                st.redoStack = [];
                                st.strokes = remaining;
                                redrawCanvas(idx);
                                scheduleSaveStroke(idx);
                            }}
                        }}
                        st.lassoPoints = [];
                        return;
                    }}

                    if (st.eraser) {{
                        if (st.erasedInDrag) scheduleSaveStroke(idx);
                        st.erasedInDrag = false;
                        return;
                    }}

                    // 涂抹擦除识别（Scribble to Erase）：仅针对普通笔迹且未拉直
                    if (st.currentStroke && !st.currentStroke.highlighter && !st.isSnappedLine) {{
                        const curPts = st.currentStroke.points;
                        if (isScribbleGesture(curPts) && st.strokes.length > 1) {{
                            const prevStrokes = st.strokes.slice(0, -1);
                            const remaining = prevStrokes.filter(s => !strokesOverlapScribble(s, curPts));
                            if (remaining.length < prevStrokes.length) {{
                                st.strokes = remaining;
                                st.currentStroke = null;
                                st.activePathEl = null;
                                redrawCanvas(idx);
                                scheduleSaveStroke(idx);
                                showSaveToast('✨ 涂抹擦除');
                                return;
                            }}
                        }}
                    }}

                    st.currentStroke = null;
                    st.activePathEl = null;
                    st.isSnappedLine = false;
                    scheduleSaveStroke(idx);
                }};
                svg.addEventListener('pointerup', stopDraw);
                svg.addEventListener('pointercancel', stopDraw);
            }});
            updatePalmUI();
        }}

        function toggleFullscreenCard(idx, btn) {{
            const card = document.getElementById('card-' + idx);
            const isFs = card.classList.toggle('fullscreen-mode');
            btn.classList.toggle('is-fs', isFs);
            btn.textContent = isFs ? '✖️ 退出全屏' : '🖥️ 全屏';
            document.body.style.overflow = isFs ? 'hidden' : '';
            setTimeout(() => syncCanvasSize(idx), 50);
        }}

        // === 悬浮“画中画”看图逻辑 ===
        let pinCurrentSrc = '';
        let pinDrawEnabled = false;
        let pinDrawing = false;
        let pinCurPts = [];
        let pinCurPath = null;

        function syncPinSvgViewBox() {{
            const img = document.getElementById('pin-modal-img');
            const svg = document.getElementById('pin-fig-svg');
            if (!img || !svg) return;
            if (img.naturalWidth > 0 && img.naturalHeight > 0) {{
                const vbH = (400 * img.naturalHeight / img.naturalWidth).toFixed(1);
                svg.setAttribute('viewBox', `0 0 400 ${{vbH}}`);
            }}
        }}

        function clampPinModal() {{
            const modal = document.getElementById('pin-figure-modal');
            if (!modal || modal.classList.contains('hidden')) return;
            const rect = modal.getBoundingClientRect();
            const maxLeft = Math.max(8, window.innerWidth - rect.width - 8);
            const maxTop = Math.max(8, window.innerHeight - 44);
            if (modal.style.left) {{
                const curLeft = parseFloat(modal.style.left) || 8;
                const curTop = parseFloat(modal.style.top) || 72;
                modal.style.left = Math.min(Math.max(8, curLeft), maxLeft) + 'px';
                modal.style.top = Math.min(Math.max(8, curTop), maxTop) + 'px';
            }}
        }}

        function openPinFigure(src, title) {{
            const modal = document.getElementById('pin-figure-modal');
            const img = document.getElementById('pin-modal-img');
            const titleEl = document.getElementById('pin-modal-title');
            if (!modal || !img) return;
            if (src !== pinCurrentSrc) {{
                clearPinDraw();
                pinCurrentSrc = src;
                img.onload = syncPinSvgViewBox;
                img.src = src;
            }}
            if (titleEl) titleEl.textContent = '📌 ' + (title || '悬浮配图');
            modal.classList.remove('hidden');
            if (img.complete && img.naturalWidth > 0) syncPinSvgViewBox();
            clampPinModal();
        }}

        function closePinFigure() {{
            const modal = document.getElementById('pin-figure-modal');
            if (modal) modal.classList.add('hidden');
            pinDrawEnabled = false;
            const svg = document.getElementById('pin-fig-svg');
            const btn = document.getElementById('pin-draw-btn');
            if (svg) svg.classList.remove('drawing-enabled');
            if (btn) btn.classList.remove('active');
        }}

        function resizePinFigure(delta) {{
            const modal = document.getElementById('pin-figure-modal');
            if (!modal) return;
            const curW = modal.getBoundingClientRect().width || 320;
            const maxW = Math.min(580, window.innerWidth - 24);
            const nextW = Math.min(maxW, Math.max(220, curW + delta));
            modal.style.width = nextW + 'px';
            clampPinModal();
        }}

        function togglePinDraw() {{
            pinDrawEnabled = !pinDrawEnabled;
            const svg = document.getElementById('pin-fig-svg');
            const btn = document.getElementById('pin-draw-btn');
            if (svg) svg.classList.toggle('drawing-enabled', pinDrawEnabled);
            if (btn) btn.classList.toggle('active', pinDrawEnabled);
            if (pinDrawEnabled) showSaveToast('✏️ 浮窗红笔标注已开启');
        }}

        function clearPinDraw() {{
            const svg = document.getElementById('pin-fig-svg');
            if (!svg) return;
            while (svg.firstChild) svg.removeChild(svg.firstChild);
        }}

        function initPinModalInteractions() {{
            const modal = document.getElementById('pin-figure-modal');
            const header = document.getElementById('pin-modal-header');
            const svg = document.getElementById('pin-fig-svg');
            if (!modal || !header || !svg) return;

            let dragging = false, startX = 0, startY = 0, origLeft = 0, origTop = 0;
            header.addEventListener('pointerdown', (e) => {{
                if (e.target.closest('button')) return;
                e.preventDefault();
                try {{ header.setPointerCapture(e.pointerId); }} catch (err) {{}}
                dragging = true;
                const rect = modal.getBoundingClientRect();
                origLeft = rect.left;
                origTop = rect.top;
                startX = e.clientX;
                startY = e.clientY;
                modal.style.right = 'auto';
                modal.style.left = origLeft + 'px';
                modal.style.top = origTop + 'px';
            }});
            header.addEventListener('pointermove', (e) => {{
                if (!dragging) return;
                const rect = modal.getBoundingClientRect();
                const nextL = Math.min(Math.max(8, origLeft + (e.clientX - startX)), Math.max(8, window.innerWidth - rect.width - 8));
                const nextT = Math.min(Math.max(8, origTop + (e.clientY - startY)), Math.max(8, window.innerHeight - 44));
                modal.style.left = nextL + 'px';
                modal.style.top = nextT + 'px';
            }});
            const stopDrag = () => {{ dragging = false; }};
            header.addEventListener('pointerup', stopDrag);
            header.addEventListener('pointercancel', stopDrag);

            function getPinPt(ev) {{
                const rect = svg.getBoundingClientRect();
                const vb = svg.viewBox.baseVal;
                const sx = (vb && vb.width > 0) ? (vb.width / rect.width) : 1;
                const sy = (vb && vb.height > 0) ? (vb.height / rect.height) : 1;
                return {{ x: (ev.clientX - rect.left) * sx, y: (ev.clientY - rect.top) * sy }};
            }}
            svg.addEventListener('pointerdown', (e) => {{
                if (!pinDrawEnabled) return;
                if (palmRejection && e.pointerType === 'touch') return;
                if (!e.isPrimary) return;
                e.preventDefault();
                try {{ svg.setPointerCapture(e.pointerId); }} catch (err) {{}}
                syncPinSvgViewBox();
                pinDrawing = true;
                const pt = getPinPt(e);
                pinCurPts = [pt];
                const path = document.createElementNS(SVG_NS, 'path');
                path.setAttribute('fill', 'none');
                path.setAttribute('stroke', '#dc2626');
                path.setAttribute('stroke-width', '2.5');
                path.setAttribute('stroke-linecap', 'round');
                path.setAttribute('stroke-linejoin', 'round');
                path.setAttribute('d', buildSmoothPathD(pinCurPts));
                svg.appendChild(path);
                pinCurPath = path;
            }});
            svg.addEventListener('pointermove', (e) => {{
                if (!pinDrawing || !pinCurPath) return;
                e.preventDefault();
                const pt = getPinPt(e);
                const prev = pinCurPts[pinCurPts.length - 1];
                if (prev && Math.hypot(pt.x - prev.x, pt.y - prev.y) < 1.2) return;
                pinCurPts.push(pt);
                pinCurPath.setAttribute('d', buildSmoothPathD(pinCurPts));
            }});
            const stopPinDraw = () => {{
                pinDrawing = false;
                pinCurPts = [];
                pinCurPath = null;
            }};
            svg.addEventListener('pointerup', stopPinDraw);
            svg.addEventListener('pointercancel', stopPinDraw);
        }}

        function clearSelection(idx) {{
            const st = canvasStates[idx];
            if (st && st.selectedIndices && st.selectedIndices.length > 0) {{
                st.selectedIndices = [];
                st.moveBox = null;
                redrawCanvas(idx);
            }}
        }}

        function setPen(idx, color, btn) {{
            const st = canvasStates[idx];
            st.color = color;
            st.eraser = false;
            st.highlighter = false;
            st.lassoErase = false;
            st.lassoMove = false;
            localStorage.setItem('pen_pref_color', color);
            clearSelection(idx);
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn):not(.sol-tool-btn):not(.pin-fig-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setHighlighter(idx, btn) {{
            const st = canvasStates[idx];
            st.highlighter = true;
            st.eraser = false;
            st.lassoErase = false;
            st.lassoMove = false;
            clearSelection(idx);
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn):not(.sol-tool-btn):not(.pin-fig-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setSize(idx, width, btn) {{
            const st = canvasStates[idx];
            st.baseWidth = width;
            localStorage.setItem('pen_pref_size', String(width));
            const bar = btn.parentElement;
            bar.querySelectorAll('.size-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            // 若此前在橡皮/套索模式下切粗细，自动切回画笔并同步按钮高亮
            if (st.eraser || st.lassoErase || st.lassoMove) {{
                st.eraser = false;
                st.lassoErase = false;
                st.lassoMove = false;
                clearSelection(idx);
                bar.querySelectorAll('.tool-btn:not(.size-btn):not(.sol-tool-btn):not(.pin-fig-btn)').forEach(b => {{
                    b.classList.toggle('active', b.classList.contains('pen-btn') && b.dataset.color === st.color);
                }});
            }}
        }}

        function setEraser(idx, btn) {{
            const st = canvasStates[idx];
            st.eraser = true;
            st.highlighter = false;
            st.lassoErase = false;
            st.lassoMove = false;
            clearSelection(idx);
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn):not(.sol-tool-btn):not(.pin-fig-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setLassoErase(idx, btn) {{
            const st = canvasStates[idx];
            st.lassoErase = true;
            st.lassoMove = false;
            st.eraser = false;
            st.highlighter = false;
            clearSelection(idx);
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn):not(.sol-tool-btn):not(.pin-fig-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setLassoMove(idx, btn) {{
            const st = canvasStates[idx];
            st.lassoMove = true;
            st.lassoErase = false;
            st.eraser = false;
            st.highlighter = false;
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn):not(.sol-tool-btn):not(.pin-fig-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function undoCanvas(idx) {{
            const st = canvasStates[idx];
            if (st.undoStack && st.undoStack.length > 0) {{
                st.redoStack.push(st.strokes.slice());
                st.strokes = st.undoStack.pop();
                redrawCanvas(idx);
                scheduleSaveStroke(idx);
            }}
        }}

        function redoCanvas(idx) {{
            const st = canvasStates[idx];
            if (st.redoStack && st.redoStack.length > 0) {{
                st.undoStack.push(st.strokes.slice());
                st.strokes = st.redoStack.pop();
                redrawCanvas(idx);
                scheduleSaveStroke(idx);
            }}
        }}

        function clearCanvas(idx) {{
            if (!confirm('确定要清空本题的所有手写笔迹吗？')) return;
            const svg = document.getElementById('canvas-' + idx);
            const id = svg.dataset.id;
            const st = canvasStates[idx];
            if (st.saveTimer) clearTimeout(st.saveTimer);
            st.undoStack.push(st.strokes.slice());
            st.strokes = [];
            st.redoStack = [];
            st.legacyImgUrl = null;
            redrawCanvas(idx);
            localStorage.removeItem(getStrokeStorageKey(id));
            if (IS_LAN_SERVER) {{
                fetch('/api/save_stroke', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ exam: 'shared', id, dataUrl: '' }})
                }}).catch(() => {{}});
            }}
            showSaveToast('🗑️ 画板已清空');
        }}

        function toggleScratchSpace(idx, btn) {{
            const space = document.getElementById('space-' + idx);
            const isTall = space.style.height === '480px';
            space.style.height = isTall ? '260px' : '480px';
            setTimeout(() => syncCanvasSize(idx), 220);
        }}

        // === 右侧滑出式“对答案抽屉”逻辑 ===
        let activeDrawerIdx = null;
        const DRAWER_WIDTHS = [360, 410, 500];
        let drawerWidthIdx = 1;
        const DRAWER_HEIGHTS = ['48vh', '62vh', '76vh'];
        let drawerHeightIdx = 0;

        function syncDrawerMasteryBtn() {{
            const btn = document.getElementById('drawer-mastery-btn');
            if (!btn || activeDrawerIdx === null) return;
            const solEl = document.getElementById('sol-' + activeDrawerIdx);
            const qid = solEl ? solEl.dataset.qid : '';
            const done = !!(qid && masteryMap[qid]);
            btn.classList.toggle('is-done', done);
            btn.textContent = done ? '✅ 已掌握' : '⬜ 标记已掌握';
        }}

        function restoreDrawerSolution() {{
            if (activeDrawerIdx === null) return;
            const solEl = document.getElementById('sol-' + activeDrawerIdx);
            const anchor = document.getElementById('sol-anchor-' + activeDrawerIdx);
            const cardBtn = document.getElementById('sol-btn-' + activeDrawerIdx);
            const toolBtn = document.getElementById('sol-tool-btn-' + activeDrawerIdx);
            if (solEl) {{
                solEl.querySelectorAll('.solution-section').forEach(s => s.classList.remove('hidden'));
                solEl.classList.add('hidden');
                if (anchor && anchor.parentNode) {{
                    anchor.parentNode.insertBefore(solEl, anchor.nextSibling);
                }}
            }}
            if (cardBtn) cardBtn.textContent = '👁️ 查看错因与解析';
            if (toolBtn) toolBtn.classList.remove('active');
        }}

        function openSolutionDrawer(idx) {{
            restoreDrawerSolution();
            const solEl = document.getElementById('sol-' + idx);
            const body = document.getElementById('sol-drawer-body');
            const drawer = document.getElementById('solution-drawer');
            if (!solEl || !body || !drawer) return;

            body.innerHTML = '';
            body.appendChild(solEl);
            solEl.classList.remove('hidden');
            body.scrollTop = 0;

            activeDrawerIdx = idx;
            const titleEl = document.getElementById('sol-drawer-title');
            if (titleEl) titleEl.textContent = `📋 第 ${{idx}} 题 · 错因与解析`;

            const pinBtn = document.getElementById('drawer-pin-btn');
            if (pinBtn) pinBtn.classList.toggle('hidden', !solEl.dataset.img);

            const tipTab = document.getElementById('drawer-tab-tip');
            if (tipTab) tipTab.classList.toggle('hidden', solEl.dataset.hasTip !== '1');

            const allTab = document.querySelector('#sol-drawer-tabs .drawer-tab[data-tab="all"]');
            setDrawerTab('all', allTab);

            const cardBtn = document.getElementById('sol-btn-' + idx);
            const toolBtn = document.getElementById('sol-tool-btn-' + idx);
            if (cardBtn) cardBtn.textContent = '🙈 收起解析';
            if (toolBtn) toolBtn.classList.add('active');

            drawer.classList.add('open');
            drawer.setAttribute('aria-hidden', 'false');
            document.body.classList.add('drawer-open');
            syncDrawerMasteryBtn();

            if (window.MathJax && MathJax.typesetPromise) {{
                MathJax.typesetPromise([solEl]).catch(() => {{}});
            }}
        }}

        function closeSolutionDrawer() {{
            restoreDrawerSolution();
            activeDrawerIdx = null;
            const drawer = document.getElementById('solution-drawer');
            if (drawer) {{
                drawer.classList.remove('open');
                drawer.setAttribute('aria-hidden', 'true');
            }}
            document.body.classList.remove('drawer-open');
        }}

        function toggleSolution(idx) {{
            const drawer = document.getElementById('solution-drawer');
            if (activeDrawerIdx === idx && drawer && drawer.classList.contains('open')) {{
                closeSolutionDrawer();
            }} else {{
                openSolutionDrawer(idx);
            }}
        }}

        function setDrawerTab(tab, btn) {{
            document.querySelectorAll('#sol-drawer-tabs .drawer-tab').forEach(b => b.classList.remove('active'));
            if (btn) btn.classList.add('active');
            document.querySelectorAll('#sol-drawer-body .solution-section').forEach(sec => {{
                sec.classList.toggle('hidden', tab !== 'all' && sec.dataset.sec !== tab);
            }});
        }}

        function cycleDrawerWidth() {{
            if (window.innerWidth <= 768) {{
                drawerHeightIdx = (drawerHeightIdx + 1) % DRAWER_HEIGHTS.length;
                document.documentElement.style.setProperty('--drawer-h', DRAWER_HEIGHTS[drawerHeightIdx]);
            }} else {{
                drawerWidthIdx = (drawerWidthIdx + 1) % DRAWER_WIDTHS.length;
                document.documentElement.style.setProperty('--drawer-w', DRAWER_WIDTHS[drawerWidthIdx] + 'px');
            }}
        }}

        function openDrawerFigure() {{
            if (activeDrawerIdx === null) return;
            const solEl = document.getElementById('sol-' + activeDrawerIdx);
            if (solEl && solEl.dataset.img) {{
                openPinFigure(solEl.dataset.img, `第 ${{activeDrawerIdx}} 题配图`);
            }}
        }}

        function quickRedPenFromDrawer() {{
            if (activeDrawerIdx === null) return;
            const card = document.getElementById('card-' + activeDrawerIdx);
            const redBtn = card ? card.querySelector('.scratchpad-toolbar .pen-btn[data-color="#dc2626"]') : null;
            if (redBtn) {{
                setPen(activeDrawerIdx, '#dc2626', redBtn);
                showSaveToast('🔴 已切红笔，直接在左侧订正');
            }}
        }}

        function toggleMasteryFromDrawer() {{
            if (activeDrawerIdx === null) return;
            const solEl = document.getElementById('sol-' + activeDrawerIdx);
            if (solEl && solEl.dataset.qid) {{
                toggleMastery(solEl.dataset.qid);
            }}
        }}

        document.addEventListener('keydown', (e) => {{
            if (e.key === 'Escape' && activeDrawerIdx !== null) {{
                closeSolutionDrawer();
            }}
        }});

        function toggleVariation(idx, btn) {{
            const el = document.getElementById('var-' + idx);
            const isHidden = el.classList.contains('hidden');
            el.classList.toggle('hidden');
            btn.textContent = isHidden ? '收起变式题' : '🔥 做一道变式题';
            if (isHidden) {{
                setTimeout(() => syncCanvasSize('var_' + idx), 30);
            }}
        }}

        function toggleVarAns(idx, btn) {{
            const el = document.getElementById('var-ans-' + idx);
            const isHidden = el.classList.contains('hidden');
            el.classList.toggle('hidden');
            btn.textContent = isHidden ? '隐藏变式解析' : '查看变式题解析';
        }}

        function toggleMastery(id, btn) {{
            masteryMap[id] = !masteryMap[id];
            localStorage.setItem(STORAGE_KEY, JSON.stringify(masteryMap));
            if (IS_LAN_SERVER) {{
                fetch('/api/mastery', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ exam: 'shared', mastery: masteryMap }})
                }}).catch(() => {{}});
            }}
            renderMasteryUI();
            if (document.getElementById('hide-mastered').checked) applyFilters();
        }}

        function renderMasteryUI() {{
            const cards = document.querySelectorAll('.problem-card');
            let doneCount = 0;
            cards.forEach(card => {{
                const id = card.dataset.id;
                const btn = card.querySelector('.btn-mastery');
                if (masteryMap[id]) {{
                    doneCount++;
                    card.classList.add('mastered');
                    btn.classList.add('is-done');
                    btn.textContent = '✅ 已掌握';
                }} else {{
                    card.classList.remove('mastered');
                    btn.classList.remove('is-done');
                    btn.textContent = '⬜ 待复习';
                }}
            }});
            document.getElementById('progress-text').textContent = `已掌握 ${{doneCount}} / ${{cards.length}}`;
            syncDrawerMasteryBtn();
        }}

        function getFilteredCards() {{
            const subj = document.getElementById('filter-subject').value;
            const err = document.getElementById('filter-error').value;
            const hideDone = document.getElementById('hide-mastered').checked;
            return Array.from(document.querySelectorAll('.problem-card')).filter(card => {{
                if (subj !== 'ALL' && card.dataset.subject !== subj) return false;
                if (err !== 'ALL' && card.dataset.error !== err) return false;
                if (hideDone && masteryMap[card.dataset.id]) return false;
                return true;
            }});
        }}

        function applyFilters() {{
            const all = document.querySelectorAll('.problem-card');
            const visible = getFilteredCards();
            all.forEach(c => c.classList.add('hidden'));

            if (!focusMode) {{
                visible.forEach(c => {{
                    c.classList.remove('hidden');
                    syncCanvasSize(c.dataset.idx);
                }});
                document.getElementById('single-nav').classList.add('hidden');
            }} else {{
                if (visible.length > 0) {{
                    if (currentVisibleIdx >= visible.length) currentVisibleIdx = 0;
                    const activeCard = visible[currentVisibleIdx];
                    activeCard.classList.remove('hidden');
                    syncCanvasSize(activeCard.dataset.idx);
                    document.getElementById('single-indicator').textContent = `${{currentVisibleIdx + 1}} / ${{visible.length}}`;
                }} else {{
                    document.getElementById('single-indicator').textContent = '0 / 0';
                }}
                document.getElementById('single-nav').classList.remove('hidden');
            }}
        }}

        function toggleFocusMode() {{
            focusMode = !focusMode;
            currentVisibleIdx = 0;
            const btn = document.getElementById('mode-btn');
            btn.textContent = focusMode ? '📋 全部列表模式' : '🎯 单题专注模式';
            applyFilters();
        }}

        function prevCard() {{
            const visible = getFilteredCards();
            if (visible.length === 0) return;
            currentVisibleIdx = (currentVisibleIdx - 1 + visible.length) % visible.length;
            applyFilters();
        }}

        function nextCard() {{
            const visible = getFilteredCards();
            if (visible.length === 0) return;
            currentVisibleIdx = (currentVisibleIdx + 1) % visible.length;
            applyFilters();
        }}

        function randomCard() {{
            const visible = getFilteredCards();
            if (visible.length <= 1) return;
            let next;
            do {{
                next = Math.floor(Math.random() * visible.length);
            }} while (next === currentVisibleIdx);
            currentVisibleIdx = next;
            applyFilters();
        }}

        window.addEventListener('load', async () => {{
            await loadServerData();
            if (window.MathJax && MathJax.startup) {{
                try {{ await MathJax.startup.promise; }} catch (e) {{}}
            }}
            initCanvases();
            initPinModalInteractions();
            applyPaperTemplate();
            renderMasteryUI();
        }});
    </script>
</body>
</html>
    """

    output_path.write_text(full_html, encoding="utf-8")
    print(f"已生成整题批注+全屏手写刷题卷: {output_path.name} (题数: {len(mistakes)})")


def generate_anki_csv(mistakes, output_path):
    """导出符合 Anki 导入标准的 UTF-8 CSV 文件"""
    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Front", "Back", "Tags"])

        for idx, m in enumerate(mistakes, 1):
            q_html = md_to_html_basic(m["question"]).replace("\n", " ")
            diag_html = md_to_html_basic(m["diagnosis"]).replace("\n", " ")
            sol_html = md_to_html_basic(m["solution"]).replace("\n", " ")
            tip_html = md_to_html_basic(m["tips"]).replace("\n", " ")

            front = f"""
            <div style="font-size: 15px; font-weight: bold; color: #1f4e79; margin-bottom: 8px;">
                [{m['meta']['subject']}] {m['meta']['topic']} ({m['date']})
            </div>
            <div style="font-size: 14px; line-height: 1.6;">
                {q_html}
            </div>
            """

            back = f"""
            <div style="margin-bottom: 10px; border-left: 3px solid #d9534f; padding-left: 8px;">
                <b style="color: #d9534f;">【错因复盘】</b><br/>{diag_html}
            </div>
            <div style="margin-bottom: 10px; border-left: 3px solid #2e6da4; padding-left: 8px;">
                <b style="color: #2e6da4;">【标准解析】</b><br/>{sol_html}
            </div>
            {f'''<div style="margin-bottom: 10px; border-left: 3px solid #f0ad4e; padding-left: 8px;">
                <b style="color: #f0ad4e;">【秒杀技巧/核心口诀】</b><br/>{tip_html}
            </div>''' if tip_html else ''}
            """

            tags = f"{m['meta']['subject']} {m['meta']['topic']} {m['meta']['error_type']} {m['date']}"
            writer.writerow([front.strip(), back.strip(), tags.strip()])

    print(f"已生成 Anki 闪卡导入文件: {output_path.name}")


def generate_static_index_and_pwa(by_subject, by_date, all_mistakes):
    """生成支持 GitHub Pages 与 iPad PWA 离线缓存的静态首页 index.html、manifest.json 与 sw.js"""
    import urllib.parse

    SUBJECT_ICONS = {
        "数学": "📐", "物理": "⚡", "语文": "📖", "英语": "🔤",
        "化学": "🧪", "生物": "🧬", "历史": "📜", "地理": "🌍",
        "道法": "⚖️", "政治": "⚖️",
    }

    subject_items = []
    for subj, m_list in sorted(by_subject.items()):
        fname = f"考前错题重做卷_科目_{subj}.html"
        stem = f"考前错题重做卷_科目_{subj}"
        ids_csv = ",".join(m["id"] for m in m_list)
        url_path = "03_Practice_HTML/" + urllib.parse.quote(fname)
        icon = SUBJECT_ICONS.get(subj, "📘")
        subject_items.append(f"""
        <a class="exam-item subject-card" data-subj="{subj}" data-exam="{stem}" data-ids="{ids_csv}" data-total="{len(m_list)}" href="{url_path}">
            <div class="item-top">
                <span class="item-title">{icon} {subj}专项错题本</span>
                <span class="badge badge-subj">{len(m_list)} 题</span>
            </div>
            <div class="item-meta">
                <span class="meta-stroke">✏️ 已写笔迹：0 题</span>
                <span class="meta-mastery">✅ 已掌握：0 / {len(m_list)}</span>
            </div>
        </a>
        """)

    daily_items = []
    for date_str, m_list in sorted(by_date.items(), reverse=True):
        tag = date_str.replace("-", "").replace("/", "")
        fname = f"考前错题重做卷_{tag}.html"
        stem = f"考前错题重做卷_{tag}"
        ids_csv = ",".join(m["id"] for m in m_list)
        url_path = "03_Practice_HTML/" + urllib.parse.quote(fname)
        daily_items.append(f"""
        <a class="exam-item" data-exam="{stem}" data-ids="{ids_csv}" data-total="{len(m_list)}" href="{url_path}">
            <div class="item-top">
                <span class="item-title">📅 {stem}</span>
                <span class="badge badge-day">每日专练 · {len(m_list)} 题</span>
            </div>
            <div class="item-meta">
                <span class="meta-stroke">✏️ 已写笔迹：0 题</span>
                <span class="meta-mastery">✅ 已掌握：0 / {len(m_list)}</span>
            </div>
        </a>
        """)

    summary_html = ""
    if len(by_date) > 1:
        stem = "考前错题重做卷_全部待复习汇总"
        ids_csv = ",".join(m["id"] for m in all_mistakes)
        url_path = "03_Practice_HTML/" + urllib.parse.quote(stem + ".html")
        summary_html = f"""
        <div id="sec-summary">
            <div class="section-title">🎯 考前全科汇总</div>
            <div class="exam-list">
                <a class="exam-item" data-exam="{stem}" data-ids="{ids_csv}" data-total="{len(all_mistakes)}" href="{url_path}">
                    <div class="item-top">
                        <span class="item-title">🎯 {stem}</span>
                        <span class="badge badge-sum">全科汇总 · {len(all_mistakes)} 题</span>
                    </div>
                    <div class="item-meta">
                        <span class="meta-stroke">✏️ 已写笔迹：0 题</span>
                        <span class="meta-mastery">✅ 已掌握：0 / {len(all_mistakes)}</span>
                    </div>
                </a>
            </div>
        </div>
        """

    subj_pills = "".join(
        f'<button class="tab-btn" onclick="filterTab(\'subj:{s}\', this)">{SUBJECT_ICONS.get(s, "📘")} {s}</button>'
        for s in sorted(by_subject.keys())
    )

    index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="default">
    <meta name="apple-mobile-web-app-title" content="错题本">
    <link rel="manifest" href="manifest.json">
    <title>初中错题本 · 无纸化刷题中心</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
            background: #f0f4f8;
            color: #1e293b;
            margin: 0;
            padding: 20px;
        }}
        .container {{ max-width: 780px; margin: 0 auto; }}
        h1 {{ text-align: center; color: #1e3a5f; font-size: 24px; margin-bottom: 6px; }}
        .subtitle {{ text-align: center; color: #64748b; font-size: 13.5px; margin-bottom: 20px; }}
        .tab-bar {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-bottom: 22px; }}
        .tab-btn {{
            padding: 7px 15px; border-radius: 999px; border: 1.5px solid #cbd5e1;
            background: #fff; color: #334155; font-size: 13.5px; font-weight: 600; cursor: pointer;
        }}
        .tab-btn.active {{ background: #1e3a5f; color: #fff; border-color: #1e3a5f; }}
        .section-title {{ font-size: 15px; font-weight: 700; color: #334155; margin: 18px 0 10px 4px; }}
        .exam-list {{ display: flex; flex-direction: column; gap: 12px; }}
        .subject-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(245px, 1fr)); gap: 12px; }}
        .exam-item {{
            display: block; text-decoration: none; background: #fff; border: 1.5px solid #e2e8f0;
            border-radius: 12px; padding: 16px 18px; color: inherit; box-shadow: 0 2px 8px rgba(0,0,0,0.04);
        }}
        .item-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }}
        .item-title {{ font-size: 16px; font-weight: 700; color: #1e3a5f; }}
        .badge {{ font-size: 11.5px; padding: 3px 10px; border-radius: 999px; font-weight: 600; white-space: nowrap; }}
        .badge-subj {{ background: #dcfce7; color: #15803d; }}
        .badge-day {{ background: #dbeafe; color: #1d4ed8; }}
        .badge-sum {{ background: #ffedd5; color: #c2410c; }}
        .item-meta {{ display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12.5px; color: #64748b; }}
        .item-meta span {{ white-space: nowrap; }}
        .hidden {{ display: none !important; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📚 无纸化错题刷题中心</h1>
        <div class="subtitle">云端同步 · 支持离线手写 · 笔迹自动保存于本机</div>

        <div class="tab-bar">
            <button class="tab-btn active" onclick="filterTab('ALL', this)">🌟 全部展示</button>
            {subj_pills}
            <button class="tab-btn" onclick="filterTab('daily', this)">📅 按日期刷题</button>
        </div>

        <div id="sec-subject">
            <div class="section-title">📚 按科目专项突破</div>
            <div class="subject-grid">{"".join(subject_items)}</div>
        </div>

        <div id="sec-daily">
            <div class="section-title">📅 按录入日期复习</div>
            <div class="exam-list">{"".join(daily_items)}</div>
        </div>

        {summary_html}
    </div>

    <!-- 右侧滑出式“对答案抽屉”（宽屏右侧固定、窄屏底部半屏，不挤压原题画板零错位） -->
    <aside class="sol-drawer no-print" id="solution-drawer" aria-hidden="true">
        <div class="sol-drawer-header">
            <span class="sol-drawer-title" id="sol-drawer-title">📋 错因与标准解析</span>
            <div class="sol-drawer-actions">
                <button class="drawer-hdr-btn hidden" id="drawer-pin-btn" onclick="openDrawerFigure()" title="浮窗对照原图">📌 原图</button>
                <button class="drawer-hdr-btn" id="drawer-size-btn" onclick="cycleDrawerWidth()" title="切换抽屉大小">↔️</button>
                <button class="drawer-hdr-btn" onclick="closeSolutionDrawer()" title="关闭解析抽屉 (Esc)">✖️</button>
            </div>
        </div>
        <div class="sol-drawer-tabs" id="sol-drawer-tabs">
            <button class="drawer-tab active" data-tab="all" onclick="setDrawerTab('all', this)">全部</button>
            <button class="drawer-tab" data-tab="error" onclick="setDrawerTab('error', this)">错因复盘</button>
            <button class="drawer-tab" data-tab="sol" onclick="setDrawerTab('sol', this)">标准解析</button>
            <button class="drawer-tab" data-tab="tip" id="drawer-tab-tip" onclick="setDrawerTab('tip', this)">秒杀技巧</button>
        </div>
        <div class="sol-drawer-body" id="sol-drawer-body"></div>
        <div class="sol-drawer-footer">
            <button class="drawer-foot-btn btn-redpen" onclick="quickRedPenFromDrawer()">🔴 切红笔订正</button>
            <button class="drawer-foot-btn btn-drawer-mastery" id="drawer-mastery-btn" onclick="toggleMasteryFromDrawer()">⬜ 标记已掌握</button>
        </div>
    </aside>

    <script>
        function filterTab(mode, btn) {{
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const secSubj = document.getElementById('sec-subject');
            const secDaily = document.getElementById('sec-daily');
            const secSum = document.getElementById('sec-summary');

            if (mode === 'ALL') {{
                secSubj.classList.remove('hidden');
                secDaily.classList.remove('hidden');
                if (secSum) secSum.classList.remove('hidden');
                document.querySelectorAll('.subject-card').forEach(c => c.classList.remove('hidden'));
            }} else if (mode === 'daily') {{
                secSubj.classList.add('hidden');
                secDaily.classList.remove('hidden');
                if (secSum) secSum.classList.remove('hidden');
            }} else if (mode.startsWith('subj:')) {{
                const target = mode.split(':')[1];
                secSubj.classList.remove('hidden');
                secDaily.classList.add('hidden');
                if (secSum) secSum.classList.add('hidden');
                document.querySelectorAll('.subject-card').forEach(c => {{
                    if (c.dataset.subj === target) c.classList.remove('hidden');
                    else c.classList.add('hidden');
                }});
            }}
        }}

        // 读取跨卷互通的全局 localStorage，精准统计每卷的笔迹题数与已掌握题数
        window.addEventListener('DOMContentLoaded', () => {{
            let globalMastery = {{}};
            try {{
                globalMastery = JSON.parse(localStorage.getItem('mistake_mastery_v2') || '{{}}');
            }} catch (e) {{}}

            document.querySelectorAll('.exam-item').forEach(card => {{
                const ids = (card.dataset.ids || '').split(',').filter(Boolean);
                const total = ids.length || parseInt(card.dataset.total || '0', 10);
                let mastered = 0;
                let strokes = 0;
                ids.forEach(qid => {{
                    if (globalMastery[qid]) mastered++;
                    if (
                        localStorage.getItem('stroke_v2_' + qid) ||
                        localStorage.getItem('stroke_v2_' + qid + '_var')
                    ) {{
                        strokes++;
                    }}
                }});
                card.querySelector('.meta-stroke').textContent = `✏️ 已写笔迹：${{strokes}} 题`;
                card.querySelector('.meta-mastery').textContent = `✅ 已掌握：${{mastered}} / ${{total}}`;
            }});

            if ('serviceWorker' in navigator && window.location.protocol.startsWith('http')) {{
                navigator.serviceWorker.register('sw.js').catch(() => {{}});
            }}
        }});
    </script>
</body>
</html>
    """
    (BASE_DIR / "index.html").write_text(index_html, encoding="utf-8")

    # 生成 PWA manifest.json
    manifest = {
        "name": "初中无纸化错题本",
        "short_name": "错题本",
        "start_url": "./index.html",
        "display": "standalone",
        "background_color": "#f0f4f8",
        "theme_color": "#1e3a5f",
        "icons": []
    }
    import json
    (BASE_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # 生成轻量级离线缓存 Service Worker (sw.js)，顺带预缓存 MathJax 脚本以增强断网公式渲染
    cache_urls = [
        "./", "./index.html", "./manifest.json",
        "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"
    ]
    for f in sorted((BASE_DIR / "03_Practice_HTML").glob("*.html")):
        cache_urls.append("./03_Practice_HTML/" + urllib.parse.quote(f.name))
    assets_dir = BASE_DIR / "assets"
    if assets_dir.exists():
        for img in sorted(assets_dir.glob("*")):
            if img.is_file():
                cache_urls.append("./assets/" + urllib.parse.quote(img.name))

    ver = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    sw_js = f"""const CACHE_NAME = 'mistake-book-{ver}';
const URLS_TO_CACHE = {json.dumps(cache_urls, ensure_ascii=False)};

self.addEventListener('install', event => {{
    self.skipWaiting();
    event.waitUntil(
        caches.open(CACHE_NAME).then(cache => cache.addAll(URLS_TO_CACHE)).catch(() => {{}})
    );
}});

self.addEventListener('activate', event => {{
    event.waitUntil(
        caches.keys().then(keys => Promise.all(
            keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k))
        ))
    );
}});

self.addEventListener('fetch', event => {{
    if (event.request.method !== 'GET') return;
    event.respondWith(
        fetch(event.request)
            .then(resp => {{
                const clone = resp.clone();
                caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone)).catch(() => {{}});
                return resp;
            }})
            .catch(() => caches.match(event.request))
    );
}});
"""
    (BASE_DIR / "sw.js").write_text(sw_js, encoding="utf-8")
    print("已生成静态首页 index.html 与 PWA 离线缓存 (manifest.json, sw.js)")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    all_mistakes = load_all_mistakes()

    print(f"扫描完毕: 题库中共有 {len(all_mistakes)} 道待复习错题。")
    if not all_mistakes:
        print("提示: 02_Mistakes_MD/ 暂无标记为 'mastery: 待复习' 的错题。")
        return

    by_date = defaultdict(list)
    for m in all_mistakes:
        d = m.get("date") or "未知日期"
        by_date[d].append(m)

    print(f"按日期切分: 共发现 {len(by_date)} 个不同日期的错题批次: {list(by_date.keys())}")

    for date_str, m_list in sorted(by_date.items()):
        tag = date_str.replace("-", "").replace("/", "")
        parts = date_str.split("-")
        zh_date = f"{parts[0]}年{parts[1]}月{parts[2]}日" if len(parts) == 3 else date_str

        daily_html = OUTPUT_DIR / f"考前错题重做卷_{tag}.html"
        daily_csv = OUTPUT_DIR / f"错题_Anki导入_{tag}.csv"

        subtitle = f"录入批次：{zh_date} 当日专属交互重做本  |  支持全屏作答 & 直接在题干/配图上画辅助线"
        generate_html_exam(m_list, daily_html, subtitle, zh_date)
        generate_anki_csv(m_list, daily_csv)

    # 按科目分类生成专项错题重做本（语文、数学、物理等）
    by_subject = defaultdict(list)
    for m in all_mistakes:
        subj = m["meta"].get("subject") or "未分类"
        by_subject[subj].append(m)

    for subj, m_list in sorted(by_subject.items()):
        subj_html = OUTPUT_DIR / f"考前错题重做卷_科目_{subj}.html"
        subj_sub = f"科目专项：{subj}错题本（共 {len(m_list)} 题）  |  支持全屏作答 & 直接在题干/配图上画辅助线"
        generate_html_exam(m_list, subj_html, subj_sub, f"{subj}专项")

    if len(by_date) > 1:
        total_html = OUTPUT_DIR / "考前错题重做卷_全部待复习汇总.html"
        total_csv = OUTPUT_DIR / "错题_Anki导入_全部待复习汇总.csv"
        today_zh = datetime.date.today().strftime("%Y年%m月%d日")
        total_sub = f"汇总生成日期：{today_zh}  |  支持全屏作答 & 直接在题干/配图上画辅助线"
        generate_html_exam(all_mistakes, total_html, total_sub, "全量待复习汇总")
        generate_anki_csv(all_mistakes, total_csv)

    generate_static_index_and_pwa(by_subject, by_date, all_mistakes)


if __name__ == "__main__":
    main()
