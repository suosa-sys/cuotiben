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
    """将基础 Markdown 语法转换为 HTML，同时保留 LaTeX 公式"""
    if not text:
        return ""

    def img_repl(m):
        src = m.group(1).strip()
        return f'<div class="img-container"><img src="{src}" /></div>'

    text = re.sub(r"!\[.*?\]\((.*?)\)", img_repl, text)
    text = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", text)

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
            html_lines.append(f"<p>{line_s}</p>")

    return "\n".join(html_lines)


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

                mistakes.append({
                    "id": f"{item_date}_{yaml_data['subject']}_{len(mistakes)+1}",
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

        var_block = ""
        if var_q_html:
            vkey = f"var_{idx}"
            var_block = f"""
            <div class="var-panel hidden" id="var-{idx}">
                <div class="var-header">🔥 【举一反三 · 同类变式巩固】</div>
                <div class="scratchpad-toolbar no-print">
                    <span class="toolbar-label">✏️ 变式批注</span>
                    <div class="toolbar-tools">
                        <button class="tool-btn active" onclick="setPen('{vkey}', '#1e293b', this)" title="黑笔">⚫</button>
                        <button class="tool-btn" onclick="setPen('{vkey}', '#dc2626', this)" title="红笔">🔴</button>
                        <button class="tool-btn" onclick="setPen('{vkey}', '#2563eb', this)" title="蓝笔">🔵</button>
                        <button class="tool-btn" onclick="setHighlighter('{vkey}', this)" title="荧光笔划重点">🖍️</button>
                        <button class="tool-btn" onclick="setEraser('{vkey}', this)" title="橡皮擦">🧹</button>
                        <button class="tool-btn" onclick="setLassoErase('{vkey}', this)" title="圈选擦除：画圈消除圈内笔迹">⭕</button>
                        <span class="tool-sep">|</span>
                        <button class="tool-btn size-btn active" onclick="setSize('{vkey}', 2.0, this)" title="细笔">细</button>
                        <button class="tool-btn size-btn" onclick="setSize('{vkey}', 3.2, this)" title="中笔">中</button>
                        <button class="tool-btn size-btn" onclick="setSize('{vkey}', 5.0, this)" title="粗笔">粗</button>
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
                    <canvas class="scratch-canvas no-print" id="canvas-{vkey}" data-id="{m['id']}_var"></canvas>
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
                    <button class="tool-btn active" onclick="setPen({idx}, '#1e293b', this)" title="黑笔">⚫</button>
                    <button class="tool-btn" onclick="setPen({idx}, '#dc2626', this)" title="红笔">🔴</button>
                    <button class="tool-btn" onclick="setPen({idx}, '#2563eb', this)" title="蓝笔">🔵</button>
                    <button class="tool-btn" onclick="setHighlighter({idx}, this)" title="荧光笔划重点">🖍️</button>
                    <button class="tool-btn" onclick="setEraser({idx}, this)" title="橡皮擦">🧹</button>
                    <button class="tool-btn" onclick="setLassoErase({idx}, this)" title="圈选擦除：画圈消除圈内笔迹">⭕</button>
                    <span class="tool-sep">|</span>
                    <button class="tool-btn size-btn active" onclick="setSize({idx}, 2.0, this)" title="细笔">细</button>
                    <button class="tool-btn size-btn" onclick="setSize({idx}, 3.2, this)" title="中笔">中</button>
                    <button class="tool-btn size-btn" onclick="setSize({idx}, 5.0, this)" title="粗笔">粗</button>
                    <span class="tool-sep">|</span>
                    <button class="tool-btn" onclick="undoCanvas({idx})" title="撤销">↩️</button>
                    <button class="tool-btn" onclick="redoCanvas({idx})" title="重做">↪️</button>
                    <button class="tool-btn" onclick="clearCanvas({idx})" title="清空">🗑️</button>
                    <button class="tool-btn" onclick="toggleScratchSpace({idx}, this)" title="加高草稿区">↕️</button>
                </div>
            </div>

            <!-- 整题可手写区域：覆盖题干 + 配图 + 下方演算白板 -->
            <div class="drawable-zone" id="zone-{idx}">
                <div class="problem-body">
                    {q_html}
                </div>
                <div class="scratch-space" id="space-{idx}"></div>
                <canvas class="scratch-canvas no-print" id="canvas-{idx}" data-id="{m['id']}"></canvas>
            </div>

            <!-- 交互操作按钮 -->
            <div class="action-bar no-print">
                <button class="btn btn-primary" onclick="toggleSolution({idx}, this)">👁️ 查看错因与解析</button>
                {f'<button class="btn btn-accent" onclick="toggleVariation({idx}, this)">🔥 做一道变式题</button>' if var_q_html else ''}
            </div>

            <!-- 默认隐藏的解析与诊断区 -->
            <div class="solution-panel hidden" id="sol-{idx}">
                <div class="solution-section">
                    <div class="sec-title error-title">【错因复盘】</div>
                    <div class="sec-content">{diag_html}</div>
                </div>
                <div class="solution-section">
                    <div class="sec-title sol-title">【标准解析】</div>
                    <div class="sec-content">{sol_html}</div>
                </div>
                {f'''<div class="solution-section">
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
        /* 单题全屏沉浸模式 */
        .problem-card.fullscreen-mode {{
            position: fixed;
            inset: 0;
            z-index: 9999;
            margin: 0;
            border-radius: 0;
            border: none;
            overflow-y: auto;
            padding: 16px 24px 40px 24px;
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

        /* 整题可手写区域：包含题干 + 配图 + 下方草稿区 */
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
        .problem-body {{
            position: relative;
            z-index: 1;
            font-size: 15.5px;
            pointer-events: none;
            -webkit-user-select: none;
            user-select: none;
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
        .sol-title {{ color: #1d4ed8; }}
        .tip-title {{ color: #d97706; }}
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

    <script>
        const EXAM_NAME = "{exam_name}";
        const STORAGE_KEY = "{storage_key}";
        const IS_HTTP_SERVER = window.location.protocol.startsWith('http');
        const IS_LAN_SERVER = IS_HTTP_SERVER && window.location.port === '8080';
        const IS_IPAD = /iPad|Macintosh/i.test(navigator.userAgent) && navigator.maxTouchPoints > 1;
        let palmRejection = IS_IPAD;
        let masteryMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{{}}");
        let serverStrokes = {{}};
        let focusMode = false;
        let currentVisibleIdx = 0;
        const canvasStates = {{}};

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

        function togglePalmRejection() {{
            palmRejection = !palmRejection;
            updatePalmUI();
        }}

        function getStrokeStorageKey(id) {{
            return `stroke_${{EXAM_NAME}}_${{id}}`;
        }}

        async function loadServerData() {{
            if (!IS_LAN_SERVER) return;
            try {{
                const [sRes, mRes] = await Promise.all([
                    fetch(`/api/strokes?exam=${{encodeURIComponent(EXAM_NAME)}}`),
                    fetch(`/api/mastery?exam=${{encodeURIComponent(EXAM_NAME)}}`)
                ]);
                if (sRes.ok) serverStrokes = await sRes.json();
                if (mRes.ok) {{
                    const mData = await mRes.json();
                    if (Object.keys(mData).length > 0) {{
                        masteryMap = mData;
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

        function scheduleSaveStroke(idx) {{
            const st = canvasStates[idx];
            if (!st) return;
            if (st.saveTimer) clearTimeout(st.saveTimer);
            st.saveTimer = setTimeout(() => {{
                const canvas = document.getElementById('canvas-' + idx);
                const id = canvas.dataset.id;
                const dataUrl = canvas.toDataURL('image/png');

                try {{
                    localStorage.setItem(getStrokeStorageKey(id), dataUrl);
                }} catch (e) {{}}

                if (IS_LAN_SERVER) {{
                    fetch('/api/save_stroke', {{
                        method: 'POST',
                        headers: {{ 'Content-Type': 'application/json' }},
                        body: JSON.stringify({{ exam: EXAM_NAME, id, dataUrl }})
                    }}).then(r => {{
                        if (r.ok) showSaveToast('✓ 笔迹已同步至电脑');
                    }}).catch(() => {{}});
                }} else {{
                    showSaveToast('✓ 笔迹已保存');
                }}
            }}, 1200);
        }}

        function drawSmoothStroke(ctx, stroke) {{
            const pts = stroke.points;
            if (!pts || pts.length === 0) return;

            if (stroke.lassoClip) {{
                if (pts.length < 3) return;
                ctx.save();
                ctx.globalCompositeOperation = 'destination-out';
                ctx.fillStyle = 'rgba(0,0,0,1)';
                ctx.beginPath();
                ctx.moveTo(pts[0].x, pts[0].y);
                for (let i = 1; i < pts.length; i++) {{
                    ctx.lineTo(pts[i].x, pts[i].y);
                }}
                ctx.closePath();
                ctx.fill();
                ctx.restore();
                return;
            }}

            ctx.save();
            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';
            if (stroke.eraser) {{
                ctx.globalCompositeOperation = 'destination-out';
                ctx.strokeStyle = 'rgba(0,0,0,1)';
            }} else if (stroke.highlighter) {{
                ctx.globalCompositeOperation = 'multiply';
                ctx.strokeStyle = 'rgba(253, 224, 71, 0.45)';
            }} else {{
                ctx.globalCompositeOperation = 'source-over';
                ctx.strokeStyle = stroke.color;
            }}

            if (pts.length === 1) {{
                ctx.beginPath();
                ctx.arc(pts[0].x, pts[0].y, (stroke.highlighter ? 14 : stroke.baseWidth) * 0.5, 0, Math.PI * 2);
                ctx.fillStyle = stroke.eraser ? 'rgba(0,0,0,1)' : (stroke.highlighter ? 'rgba(253, 224, 71, 0.45)' : stroke.color);
                ctx.fill();
                ctx.restore();
                return;
            }}

            let lastWidth = pts[0].w;
            for (let i = 1; i < pts.length; i++) {{
                const p0 = pts[i - 1];
                const p1 = pts[i];
                const midX = (p0.x + p1.x) * 0.5;
                const midY = (p0.y + p1.y) * 0.5;
                const prevMidX = i === 1 ? p0.x : (pts[i - 2].x + p0.x) * 0.5;
                const prevMidY = i === 1 ? p0.y : (pts[i - 2].y + p0.y) * 0.5;

                ctx.beginPath();
                ctx.moveTo(prevMidX, prevMidY);
                ctx.quadraticCurveTo(p0.x, p0.y, midX, midY);
                const w = lastWidth * 0.65 + p1.w * 0.35;
                ctx.lineWidth = w;
                ctx.stroke();
                lastWidth = w;
            }}
            ctx.restore();
        }}

        function redrawCanvas(idx) {{
            const canvas = document.getElementById('canvas-' + idx);
            const st = canvasStates[idx];
            if (!st) return;
            const ctx = st.ctx;
            ctx.save();
            ctx.setTransform(1, 0, 0, 1, 0, 0);
            ctx.clearRect(0, 0, canvas.width, canvas.height);
            if (st.baseImg) {{
                ctx.drawImage(st.baseImg, 0, 0, st.baseImgW || canvas.width, st.baseImgH || canvas.height);
            }}
            ctx.restore();

            for (const stroke of st.strokes) {{
                drawSmoothStroke(ctx, stroke);
            }}
        }}

        function syncCanvasSize(idx) {{
            const zone = document.getElementById('zone-' + idx);
            const canvas = document.getElementById('canvas-' + idx);
            const st = canvasStates[idx];
            if (!zone || !canvas || !st) return;
            const rect = zone.getBoundingClientRect();
            if (rect.width <= 0 || rect.height <= 0) return;

            const dpr = window.devicePixelRatio || 1;
            const targetW = Math.round(rect.width * dpr);
            const targetH = Math.round(rect.height * dpr);
            if (canvas.width === targetW && canvas.height === targetH) return;

            // 若已有绘制内容，先保留为底图
            if (canvas.width > 0 && canvas.height > 0 && (st.strokes.length > 0 || st.baseImg)) {{
                const prevUrl = canvas.toDataURL('image/png');
                const prevW = canvas.width;
                const prevH = canvas.height;
                canvas.width = targetW;
                canvas.height = targetH;
                st.dpr = dpr;
                st.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
                st.strokes = [];
                const img = new Image();
                img.onload = () => {{
                    st.baseImg = img;
                    st.baseImgW = prevW;
                    st.baseImgH = prevH;
                    redrawCanvas(idx);
                }};
                img.src = prevUrl;
            }} else {{
                canvas.width = targetW;
                canvas.height = targetH;
                st.dpr = dpr;
                st.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
                redrawCanvas(idx);
            }}
        }}

        function calcPointWidth(stroke, p, prevPt) {{
            if (stroke.eraser) return 24;
            if (stroke.highlighter) return 16;
            const base = stroke.baseWidth;
            if (p.pressure > 0 && p.pressure !== 0.5) {{
                return base * (0.55 + p.pressure * 0.9);
            }}
            if (!prevPt) return base;
            const dt = Math.max(1, p.t - prevPt.t);
            const dist = Math.hypot(p.x - prevPt.x, p.y - prevPt.y);
            const v = dist / dt;
            const factor = Math.max(0.7, Math.min(1.25, 1.15 - v * 0.18));
            return base * factor;
        }}

        function initCanvases() {{
            document.querySelectorAll('.scratch-canvas').forEach(canvas => {{
                const idx = canvas.id.replace('canvas-', '');
                const id = canvas.dataset.id;
                const zone = document.getElementById('zone-' + idx);
                const ctx = canvas.getContext('2d');
                const dpr = window.devicePixelRatio || 1;
                const rect = zone.getBoundingClientRect();
                canvas.width = Math.max(1, Math.round(rect.width * dpr));
                canvas.height = Math.max(1, Math.round(rect.height * dpr));
                ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

                canvasStates[idx] = {{
                    ctx,
                    dpr,
                    drawing: false,
                    color: '#1e293b',
                    baseWidth: 2.0,
                    eraser: false,
                    highlighter: false,
                    lassoErase: false,
                    lassoPoints: [],
                    strokes: [],
                    redoStack: [],
                    currentStroke: null,
                    baseImg: null,
                    baseImgW: canvas.width,
                    baseImgH: canvas.height,
                    saveTimer: null
                }};

                const savedUrl = (IS_LAN_SERVER && serverStrokes[id]) ? serverStrokes[id] : localStorage.getItem(getStrokeStorageKey(id));
                if (savedUrl) {{
                    const img = new Image();
                    img.onload = () => {{
                        canvasStates[idx].baseImg = img;
                        canvasStates[idx].baseImgW = canvas.width;
                        canvasStates[idx].baseImgH = canvas.height;
                        redrawCanvas(idx);
                    }};
                    img.src = savedUrl;
                }}

                // 监听高度/宽度变化（如全屏切换、加高草稿区、图片加载完）
                if (window.ResizeObserver) {{
                    new ResizeObserver(() => syncCanvasSize(idx)).observe(zone);
                }}

                canvas.addEventListener('touchstart', (e) => {{
                    if (e.touches && e.touches.length > 1) {{
                        // 双指缩放时取消未完成的笔画，防止留下杂点
                        const st = canvasStates[idx];
                        if (st && st.drawing) {{
                            st.drawing = false;
                            st.currentStroke = null;
                        }}
                        return;
                    }}
                    if (palmRejection && e.touches && e.touches[0] && e.touches[0].touchType === 'stylus') {{
                        e.preventDefault();
                    }}
                }}, {{ passive: false }});

                canvas.addEventListener('touchmove', (e) => {{
                    if (e.touches && e.touches.length > 1) return;
                    if (palmRejection && e.touches && e.touches[0] && e.touches[0].touchType === 'stylus') {{
                        e.preventDefault();
                    }}
                }}, {{ passive: false }});

                canvas.addEventListener('pointerdown', (e) => {{
                    if (e.pointerType === 'pen' && !palmRejection) {{
                        palmRejection = true;
                        updatePalmUI();
                    }}
                    if (palmRejection && e.pointerType === 'touch') return;
                    if (!e.isPrimary) return;

                    e.preventDefault();
                    const st = canvasStates[idx];
                    st.drawing = true;
                    const rect = canvas.getBoundingClientRect();
                    const scaleX = (canvas.width / st.dpr) / rect.width;
                    const scaleY = (canvas.height / st.dpr) / rect.height;
                    const pt = {{
                        x: (e.clientX - rect.left) * scaleX,
                        y: (e.clientY - rect.top) * scaleY,
                        pressure: e.pressure || 0.5,
                        t: performance.now()
                    }};
                    if (st.lassoErase) {{
                        st.lassoPoints = [pt];
                        return;
                    }}
                    const stroke = {{
                        color: st.color,
                        baseWidth: st.baseWidth,
                        eraser: st.eraser,
                        highlighter: st.highlighter,
                        points: []
                    }};
                    pt.w = calcPointWidth(stroke, pt, null);
                    stroke.points.push(pt);
                    st.currentStroke = stroke;
                    st.strokes.push(stroke);
                    st.redoStack = [];
                }});

                canvas.addEventListener('pointermove', (e) => {{
                    const st = canvasStates[idx];
                    if (!st.drawing) return;
                    if (palmRejection && e.pointerType === 'touch') return;
                    if (!e.isPrimary) return;
                    e.preventDefault();

                    const rect = canvas.getBoundingClientRect();
                    const scaleX = (canvas.width / st.dpr) / rect.width;
                    const scaleY = (canvas.height / st.dpr) / rect.height;

                    if (st.lassoErase) {{
                        const lp = st.lassoPoints;
                        const prev = lp[lp.length - 1];
                        const nx = (e.clientX - rect.left) * scaleX;
                        const ny = (e.clientY - rect.top) * scaleY;
                        if (prev && Math.hypot(nx - prev.x, ny - prev.y) < 2.5) return;
                        lp.push({{ x: nx, y: ny }});
                        redrawCanvas(idx);
                        ctx.save();
                        ctx.beginPath();
                        ctx.moveTo(lp[0].x, lp[0].y);
                        for (let i = 1; i < lp.length; i++) ctx.lineTo(lp[i].x, lp[i].y);
                        ctx.closePath();
                        ctx.fillStyle = 'rgba(239, 68, 68, 0.12)';
                        ctx.fill();
                        ctx.setLineDash([6, 4]);
                        ctx.strokeStyle = '#ef4444';
                        ctx.lineWidth = 1.8;
                        ctx.stroke();
                        ctx.restore();
                        return;
                    }}

                    if (!st.currentStroke) return;
                    const events = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
                    const stroke = st.currentStroke;

                    for (const ev of events) {{
                        const pts = stroke.points;
                        const prevPt = pts[pts.length - 1];
                        const pt = {{
                            x: (ev.clientX - rect.left) * scaleX,
                            y: (ev.clientY - rect.top) * scaleY,
                            pressure: ev.pressure || 0.5,
                            t: performance.now()
                        }};
                        if (Math.hypot(pt.x - prevPt.x, pt.y - prevPt.y) < 1.2) continue;

                        pt.w = calcPointWidth(stroke, pt, prevPt);
                        pts.push(pt);

                        const len = pts.length;
                        if (len >= 2) {{
                            const p0 = pts[len - 2];
                            const p1 = pts[len - 1];
                            const midX = (p0.x + p1.x) * 0.5;
                            const midY = (p0.y + p1.y) * 0.5;
                            const prevMidX = len === 2 ? p0.x : (pts[len - 3].x + p0.x) * 0.5;
                            const prevMidY = len === 2 ? p0.y : (pts[len - 3].y + p0.y) * 0.5;

                            ctx.save();
                            ctx.lineCap = 'round';
                            ctx.lineJoin = 'round';
                            if (stroke.eraser) {{
                                ctx.globalCompositeOperation = 'destination-out';
                                ctx.strokeStyle = 'rgba(0,0,0,1)';
                            }} else if (stroke.highlighter) {{
                                ctx.globalCompositeOperation = 'multiply';
                                ctx.strokeStyle = 'rgba(253, 224, 71, 0.45)';
                            }} else {{
                                ctx.globalCompositeOperation = 'source-over';
                                ctx.strokeStyle = stroke.color;
                            }}
                            ctx.beginPath();
                            ctx.moveTo(prevMidX, prevMidY);
                            ctx.quadraticCurveTo(p0.x, p0.y, midX, midY);
                            ctx.lineWidth = p0.w * 0.6 + p1.w * 0.4;
                            ctx.stroke();
                            ctx.restore();
                        }}
                    }}
                }});

                const stopDraw = () => {{
                    const st = canvasStates[idx];
                    if (!st.drawing) return;
                    st.drawing = false;
                    if (st.lassoErase) {{
                        if (st.lassoPoints && st.lassoPoints.length >= 3) {{
                            st.strokes.push({{ lassoClip: true, points: st.lassoPoints.slice() }});
                            st.redoStack = [];
                            st.lassoPoints = [];
                            redrawCanvas(idx);
                            scheduleSaveStroke(idx);
                        }} else {{
                            st.lassoPoints = [];
                            redrawCanvas(idx);
                        }}
                        return;
                    }}
                    if (st.currentStroke && st.currentStroke.points.length === 1) {{
                        drawSmoothStroke(ctx, st.currentStroke);
                    }}
                    st.currentStroke = null;
                    scheduleSaveStroke(idx);
                }};
                canvas.addEventListener('pointerup', stopDraw);
                canvas.addEventListener('pointercancel', stopDraw);
                canvas.addEventListener('pointerleave', stopDraw);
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

        function setPen(idx, color, btn) {{
            const st = canvasStates[idx];
            st.color = color;
            st.eraser = false;
            st.highlighter = false;
            st.lassoErase = false;
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setHighlighter(idx, btn) {{
            const st = canvasStates[idx];
            st.highlighter = true;
            st.eraser = false;
            st.lassoErase = false;
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setSize(idx, width, btn) {{
            const st = canvasStates[idx];
            st.baseWidth = width;
            st.eraser = false;
            st.highlighter = false;
            st.lassoErase = false;
            const bar = btn.parentElement;
            bar.querySelectorAll('.size-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setEraser(idx, btn) {{
            const st = canvasStates[idx];
            st.eraser = true;
            st.highlighter = false;
            st.lassoErase = false;
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function setLassoErase(idx, btn) {{
            const st = canvasStates[idx];
            st.lassoErase = true;
            st.eraser = false;
            st.highlighter = false;
            const bar = btn.parentElement;
            bar.querySelectorAll('.tool-btn:not(.size-btn)').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }}

        function undoCanvas(idx) {{
            const st = canvasStates[idx];
            if (st.strokes.length > 0) {{
                st.redoStack.push(st.strokes.pop());
                redrawCanvas(idx);
                scheduleSaveStroke(idx);
            }}
        }}

        function redoCanvas(idx) {{
            const st = canvasStates[idx];
            if (st.redoStack && st.redoStack.length > 0) {{
                st.strokes.push(st.redoStack.pop());
                redrawCanvas(idx);
                scheduleSaveStroke(idx);
            }}
        }}

        function clearCanvas(idx) {{
            if (!confirm('确定要清空本题的所有手写笔迹吗？')) return;
            const canvas = document.getElementById('canvas-' + idx);
            const id = canvas.dataset.id;
            const st = canvasStates[idx];
            if (st.saveTimer) clearTimeout(st.saveTimer);
            st.strokes = [];
            st.redoStack = [];
            st.baseImg = null;
            redrawCanvas(idx);
            localStorage.removeItem(getStrokeStorageKey(id));
            if (IS_LAN_SERVER) {{
                fetch('/api/save_stroke', {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json' }},
                    body: JSON.stringify({{ exam: EXAM_NAME, id, dataUrl: '' }})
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

        function toggleSolution(idx, btn) {{
            const el = document.getElementById('sol-' + idx);
            const isHidden = el.classList.contains('hidden');
            el.classList.toggle('hidden');
            btn.textContent = isHidden ? '🙈 收起解析' : '👁️ 查看错因与解析';
        }}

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
                    body: JSON.stringify({{ exam: EXAM_NAME, mastery: masteryMap }})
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
        url_path = "03_Practice_HTML/" + urllib.parse.quote(fname)
        icon = SUBJECT_ICONS.get(subj, "📘")
        subject_items.append(f"""
        <a class="exam-item subject-card" data-subj="{subj}" data-exam="{stem}" data-total="{len(m_list)}" href="{url_path}">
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
        url_path = "03_Practice_HTML/" + urllib.parse.quote(fname)
        daily_items.append(f"""
        <a class="exam-item" data-exam="{stem}" data-total="{len(m_list)}" href="{url_path}">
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
        url_path = "03_Practice_HTML/" + urllib.parse.quote(stem + ".html")
        summary_html = f"""
        <div id="sec-summary">
            <div class="section-title">🎯 考前全科汇总</div>
            <div class="exam-list">
                <a class="exam-item" data-exam="{stem}" data-total="{len(all_mistakes)}" href="{url_path}">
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
        .subject-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; }}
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
        .item-meta {{ display: flex; gap: 14px; font-size: 12.5px; color: #64748b; }}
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

        // 读取本机 localStorage 统计各卷笔迹与掌握进度
        window.addEventListener('DOMContentLoaded', () => {{
            document.querySelectorAll('.exam-item').forEach(card => {{
                const exam = card.dataset.exam;
                const total = card.dataset.total;
                const mRaw = localStorage.getItem('mistake_mastery_' + exam);
                let mastered = 0;
                if (mRaw) {{
                    try {{
                        const mObj = JSON.parse(mRaw);
                        mastered = Object.values(mObj).filter(Boolean).length;
                    }} catch (e) {{}}
                }}
                let strokes = 0;
                const prefix = 'stroke_' + exam + '_';
                for (let i = 0; i < localStorage.length; i++) {{
                    if (localStorage.key(i).startsWith(prefix)) strokes++;
                }}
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

    # 生成轻量级离线缓存 Service Worker (sw.js)
    cache_urls = ["./", "./index.html", "./manifest.json"]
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
