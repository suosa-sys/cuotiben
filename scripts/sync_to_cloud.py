# -*- coding: utf-8 -*-
"""
sync_to_cloud.py
自动将最新生成的无纸化错题网页 (index.html, 03_Practice_HTML/, assets/, 02_Mistakes_MD/)
提交并推送到 GitHub 远程仓库，触发 GitHub Pages / Cloudflare Pages 自动更新。
"""

import subprocess
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def run_git(args):
    return subprocess.run(
        ["git"] + args,
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )


def main():
    if not (BASE_DIR / ".git").exists():
        print("[Sync] 当前目录尚未初始化 Git 仓库。请先初始化并关联你的 GitHub 仓库：")
        print("  git init && git branch -M main && git remote add origin https://github.com/<你的用户名>/<仓库名>.git")
        return

    res_remote = run_git(["remote", "get-url", "origin"])
    if res_remote.returncode != 0 or not res_remote.stdout.strip():
        print("[Sync] 尚未绑定 GitHub 远程仓库 (origin)。请先运行：")
        print("  git remote add origin https://github.com/<你的用户名>/<仓库名>.git")
        return

    run_git(["add", "-A"])
    status = run_git(["status", "--porcelain"])
    if not status.stdout.strip():
        print("[Sync] 云端已是最新状态，无需重复推送。")
        return

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    commit_res = run_git(["commit", "-m", f"Update mistakes {now_str}"])
    if commit_res.returncode != 0:
        print("[Sync] Commit 失败:", commit_res.stderr)
        return

    push_res = run_git(["push", "-u", "origin", "main"])
    if push_res.returncode == 0:
        print("[Sync] 已成功推送至 GitHub！约 10~30 秒后 iPad 刷新网页即可同步最新错题。")
    else:
        print("[Sync] 推送失败，请检查网络或 GitHub 登录凭证：")
        print(push_res.stderr)


if __name__ == "__main__":
    main()
