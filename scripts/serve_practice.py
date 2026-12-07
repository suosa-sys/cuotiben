# -*- coding: utf-8 -*-
"""
serve_practice.py
局域网无纸化错题刷题服务（供 iPad / 手机 / 平板浏览器直接访问）：
1. 绑定 0.0.0.0:8080，自动打印本机局域网访问地址；
2. 首页 (/) 支持按科目分类（语文、数学、物理等）与按日期分类浏览，点击即可进入；
3. 内置持久化接口，自动将 iPad/电脑上的手写草稿笔迹与“已掌握”状态实时保存到本地硬盘。
"""

import os
import re
import json
import socket
import urllib.parse
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = Path(__file__).resolve().parent.parent
PRACTICE_DIR = BASE_DIR / "03_Practice_HTML"
STROKES_DIR = PRACTICE_DIR / ".strokes"
PORT = 8080

SUBJECT_ICONS = {
    "数学": "📐",
    "物理": "⚡",
    "语文": "📖",
    "英语": "🔤",
    "化学": "🧪",
    "生物": "🧬",
    "历史": "📜",
    "地理": "🌍",
    "道法": "⚖️",
    "政治": "⚖️",
}


def get_lan_ips():
    """获取本机局域网 IPv4 地址列表"""
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            ips.append(ip)
    except Exception:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass

    return ips or ["127.0.0.1"]


def safe_exam_name(name):
    return "".join(c for c in name if c.isalnum() or c in ("_", "-", "全部待复习汇总", "考前错题重做卷", "科目"))


def get_exam_stats(stem, html_path):
    """读取某份练习卷的题数、已保存笔迹数、已掌握数（支持跨卷互通的 shared 存储）"""
    qids = []
    try:
        content = html_path.read_text(encoding="utf-8")
        qids = re.findall(r'class="problem-card"[^>]*data-id="([^"]+)"', content)
    except Exception:
        pass
    total_cnt = len(qids)

    shared_stroke_file = STROKES_DIR / "shared.json"
    shared_mastery_file = STROKES_DIR / "shared_mastery.json"

    stroke_cnt = 0
    if shared_stroke_file.exists():
        try:
            s_data = json.loads(shared_stroke_file.read_text(encoding="utf-8"))
            stroke_cnt = sum(1 for qid in qids if s_data.get(qid))
        except Exception:
            pass

    mastered_cnt = 0
    if shared_mastery_file.exists():
        try:
            m_data = json.loads(shared_mastery_file.read_text(encoding="utf-8"))
            mastered_cnt = sum(1 for qid in qids if m_data.get(qid))
        except Exception:
            pass

    return total_cnt, stroke_cnt, mastered_cnt


class PracticeHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            self.serve_index()
            return

        if path == "/api/strokes":
            qs = urllib.parse.parse_qs(parsed.query)
            exam = safe_exam_name(qs.get("exam", [""])[0])
            stroke_file = STROKES_DIR / f"{exam}.json"
            data = json.loads(stroke_file.read_text(encoding="utf-8")) if stroke_file.exists() else {}
            self.send_json(data)
            return

        if path == "/api/mastery":
            qs = urllib.parse.parse_qs(parsed.query)
            exam = safe_exam_name(qs.get("exam", [""])[0])
            mastery_file = STROKES_DIR / f"{exam}_mastery.json"
            data = json.loads(mastery_file.read_text(encoding="utf-8")) if mastery_file.exists() else {}
            self.send_json(data)
            return

        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self.send_json({"error": "invalid json"}, status=400)
            return

        STROKES_DIR.mkdir(parents=True, exist_ok=True)

        if parsed.path == "/api/save_stroke":
            exam = safe_exam_name(payload.get("exam", ""))
            qid = str(payload.get("id", ""))
            data_url = payload.get("dataUrl", "")
            stroke_file = STROKES_DIR / f"{exam}.json"

            data = json.loads(stroke_file.read_text(encoding="utf-8")) if stroke_file.exists() else {}
            if data_url:
                data[qid] = data_url
            else:
                data.pop(qid, None)
            stroke_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.send_json({"ok": True})
            return

        if parsed.path == "/api/mastery":
            exam = safe_exam_name(payload.get("exam", ""))
            mastery = payload.get("mastery", {})
            mastery_file = STROKES_DIR / f"{exam}_mastery.json"
            mastery_file.write_text(json.dumps(mastery, ensure_ascii=False), encoding="utf-8")
            self.send_json({"ok": True})
            return

        self.send_json({"error": "not found"}, status=404)

    def serve_index(self):
        html_files = sorted(PRACTICE_DIR.glob("*.html"), key=lambda p: p.name, reverse=True)

        subject_items = []
        daily_items = []
        summary_items = []
        found_subjects = []

        for f in html_files:
            stem = f.stem
            url_path = "/03_Practice_HTML/" + urllib.parse.quote(f.name)
            total_cnt, stroke_cnt, mastered_cnt = get_exam_stats(stem, f)

            if stem.startswith("考前错题重做卷_科目_"):
                subj = stem.replace("考前错题重做卷_科目_", "")
                found_subjects.append(subj)
                icon = SUBJECT_ICONS.get(subj, "📘")
                subject_items.append(f"""
                <a class="exam-item subject-card" data-cat="subject" data-subj="{subj}" href="{url_path}">
                    <div class="item-top">
                        <span class="item-title">{icon} {subj}专项错题本</span>
                        <span class="badge badge-subj">{total_cnt} 题</span>
                    </div>
                    <div class="item-meta">
                        <span>✏️ 已写笔迹：{stroke_cnt} 题</span>
                        <span>✅ 已掌握：{mastered_cnt} / {total_cnt}</span>
                    </div>
                </a>
                """)
            elif "汇总" in stem:
                summary_items.append(f"""
                <a class="exam-item" data-cat="summary" href="{url_path}">
                    <div class="item-top">
                        <span class="item-title">🎯 {stem}</span>
                        <span class="badge badge-sum">全科汇总 · {total_cnt} 题</span>
                    </div>
                    <div class="item-meta">
                        <span>✏️ 已写笔迹：{stroke_cnt} 题</span>
                        <span>✅ 已掌握：{mastered_cnt} / {total_cnt}</span>
                    </div>
                </a>
                """)
            else:
                daily_items.append(f"""
                <a class="exam-item" data-cat="daily" href="{url_path}">
                    <div class="item-top">
                        <span class="item-title">📅 {stem}</span>
                        <span class="badge badge-day">每日专练 · {total_cnt} 题</span>
                    </div>
                    <div class="item-meta">
                        <span>✏️ 已写笔迹：{stroke_cnt} 题</span>
                        <span>✅ 已掌握：{mastered_cnt} / {total_cnt}</span>
                    </div>
                </a>
                """)

        subj_pills = "".join(
            f'<button class="tab-btn" onclick="filterTab(\'subj:{s}\', this)">{SUBJECT_ICONS.get(s, "📘")} {s}</button>'
            for s in sorted(found_subjects)
        )

        index_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>初中错题本 · iPad 刷题中心</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
            background: #f0f4f8;
            color: #1e293b;
            margin: 0;
            padding: 20px;
        }}
        .container {{
            max-width: 780px;
            margin: 0 auto;
        }}
        h1 {{
            text-align: center;
            color: #1e3a5f;
            font-size: 24px;
            margin-bottom: 6px;
        }}
        .subtitle {{
            text-align: center;
            color: #64748b;
            font-size: 13.5px;
            margin-bottom: 20px;
        }}
        .tab-bar {{
            display: flex;
            flex-wrap: wrap;
            justify-content: center;
            gap: 8px;
            margin-bottom: 22px;
        }}
        .tab-btn {{
            padding: 7px 15px;
            border-radius: 999px;
            border: 1.5px solid #cbd5e1;
            background: #fff;
            color: #334155;
            font-size: 13.5px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.15s;
        }}
        .tab-btn.active {{
            background: #1e3a5f;
            color: #fff;
            border-color: #1e3a5f;
        }}
        .section-title {{
            font-size: 15px;
            font-weight: 700;
            color: #334155;
            margin: 18px 0 10px 4px;
            display: flex;
            align-items: center;
            gap: 6px;
        }}
        .exam-list {{
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}
        .subject-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(245px, 1fr));
            gap: 12px;
        }}
        .exam-item {{
            display: block;
            text-decoration: none;
            background: #fff;
            border: 1.5px solid #e2e8f0;
            border-radius: 12px;
            padding: 16px 18px;
            color: inherit;
            box-shadow: 0 2px 8px rgba(0,0,0,0.04);
            transition: transform 0.12s, border-color 0.12s;
        }}
        .exam-item:active {{ transform: scale(0.99); }}
        .exam-item:hover {{ border-color: #2563eb; }}
        .item-top {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
            margin-bottom: 8px;
        }}
        .item-title {{
            font-size: 16px;
            font-weight: 700;
            color: #1e3a5f;
        }}
        .badge {{
            font-size: 11.5px;
            padding: 3px 10px;
            border-radius: 999px;
            font-weight: 600;
            white-space: nowrap;
        }}
        .badge-subj {{ background: #dcfce7; color: #15803d; }}
        .badge-day {{ background: #dbeafe; color: #1d4ed8; }}
        .badge-sum {{ background: #ffedd5; color: #c2410c; }}
        .item-meta {{
            display: flex;
            flex-wrap: wrap;
            gap: 4px 12px;
            font-size: 12.5px;
            color: #64748b;
        }}
        .item-meta span {{
            white-space: nowrap;
        }}
        .hidden {{ display: none !important; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📚 无纸化错题刷题中心</h1>
        <div class="subtitle">按科目 / 日期分类刷题 · 手写笔迹自动实时保存至电脑</div>

        <div class="tab-bar">
            <button class="tab-btn active" onclick="filterTab('ALL', this)">🌟 全部展示</button>
            {subj_pills}
            <button class="tab-btn" onclick="filterTab('daily', this)">📅 按日期刷题</button>
        </div>

        <div id="sec-subject" class="{'hidden' if not subject_items else ''}">
            <div class="section-title">📚 按科目专项突破</div>
            <div class="subject-grid">
                {"".join(subject_items)}
            </div>
        </div>

        <div id="sec-daily" class="{'hidden' if not daily_items else ''}">
            <div class="section-title">📅 按录入日期复习</div>
            <div class="exam-list">
                {"".join(daily_items)}
            </div>
        </div>

        <div id="sec-summary" class="{'hidden' if not summary_items else ''}">
            <div class="section-title">🎯 考前全科汇总</div>
            <div class="exam-list">
                {"".join(summary_items)}
            </div>
        </div>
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
                secSum.classList.remove('hidden');
                document.querySelectorAll('.subject-card').forEach(c => c.classList.remove('hidden'));
            }} else if (mode === 'daily') {{
                secSubj.classList.add('hidden');
                secDaily.classList.remove('hidden');
                secSum.classList.remove('hidden');
            }} else if (mode.startsWith('subj:')) {{
                const target = mode.split(':')[1];
                secSubj.classList.remove('hidden');
                secDaily.classList.add('hidden');
                secSum.classList.add('hidden');
                document.querySelectorAll('.subject-card').forEach(c => {{
                    if (c.dataset.subj === target) c.classList.remove('hidden');
                    else c.classList.add('hidden');
                }});
            }}
        }}
    </script>
</body>
</html>
        """
        body = index_html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def main():
    STROKES_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), PracticeHandler)
    ips = get_lan_ips()
    print("=" * 56)
    print("  无纸化错题本局域网服务已启动（支持按科目/日期分类）！")
    print("  请用 iPad / 手机浏览器 (Safari) 访问以下地址：")
    for ip in ips:
        print(f"    ->  http://{ip}:{PORT}/")
    print("=" * 56)
    server.serve_forever()


if __name__ == "__main__":
    main()
