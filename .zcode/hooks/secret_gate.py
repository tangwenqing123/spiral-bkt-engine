# -*- coding: utf-8 -*-
"""H1 密钥扫描门（PreToolUse × Bash）—— 拦 git push/commit，gitleaks 扫描，命中 exit 2。

契约（官方 diagnosing-hooks）：exit 0=放行 / 2=阻断 / 其他非零=报错。
无运行时绕过（Q5 拍板）：误杀的唯一修复路径=改本脚本白名单→重测。
扫描载体（Q2 拍板）：gitleaks，本机固定路径（2026-12-23 实测 8.30.1 在场）。
commit 扫暂存区（gitleaks protect --staged），push 扫全历史（gitleaks detect）。
模板化自 agents-learning 实验田（2026-12-23 教学轮 34 六步验收全 GREEN 版，含漏杀第一案修复）。
"""
import sys, os, re, json, subprocess, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PAYLOAD_LOG = os.path.join(HERE, "_payload_pretooluse.log")  # 校准用：每次 Bash 触发都留痕，稳定后可关
# 2026-12-23 验收发现漏杀样例：git -C <路径> commit 绕过旧正则 git\s+(push|commit)\b →
# 放宽为「git 与 push/commit 同现即扫描」（宁可误杀：echo 里的字面 git commit 会被拦，代价=换写法；漏杀=密钥进历史）
GIT_RE = re.compile(r"\bgit\b[^\n]*\b(push|commit)\b")
# 固定常量：不拼接任何来自 payload 的内容进命令行（Mimosa 建议：参数列表、不拼 shell 字符串）
GITLEAKS = r"C:\Users\25714\bin\gitleaks.exe"

def log(raw):
    with open(PAYLOAD_LOG, "a", encoding="utf-8") as f:
        f.write("%s\tcwd=%s\t%s\n" % (datetime.datetime.now().isoformat(timespec="seconds"),
                                      os.getcwd(), raw[:2000].replace("\n", "\\n")))

def main():
    raw = sys.stdin.read() or "{}"
    log(raw)
    try:
        payload = json.loads(raw)
    except Exception:
        payload = {}
    ti = payload.get("tool_input") if isinstance(payload, dict) else None
    cmd = ti.get("command") if isinstance(ti, dict) else ""
    if not cmd:
        m = re.search(r'"command"\s*:\s*"([^"]*)"', raw)
        cmd = m.group(1) if m else ""
    if not GIT_RE.search(cmd or ""):
        sys.exit(0)  # 快路径：非 git push/commit 零开销放行

    project_dir = os.environ.get("ZCODE_PROJECT_DIR") or os.getcwd()
    if not os.path.isdir(os.path.join(project_dir, ".git")):
        # 不可验证=不放行（无逃生门）
        sys.stdout.write(u"密钥门：目标目录不是 git 仓库，无法扫描——git push/commit 已拦（先确认在正确的仓库里）。\n")
        sys.exit(2)

    try:
        if re.search(r"\bgit\b[^\n]*\bpush\b", cmd):
            # push 扫全历史（最后一道门，宁可慢）
            r = subprocess.run([GITLEAKS, "detect", "--no-banner", "--redact"],
                               capture_output=True, text=True, cwd=project_dir, timeout=120)
        else:
            # commit 扫暂存区
            r = subprocess.run([GITLEAKS, "protect", "--staged", "--no-banner", "--redact"],
                               capture_output=True, text=True, cwd=project_dir, timeout=120)
    except Exception as e:
        sys.stdout.write(u"密钥门：扫描器运行失败（%s）——不放行。\n" % e)
        sys.exit(2)

    if r.returncode == 1:
        detail = (r.stdout or r.stderr or u"")[:1500]
        sys.stdout.write(
            u"密钥门：扫描命中疑似密钥，git 操作已拦。\n%s\n"
            u"处理：密钥只放 .env 不入库，清理后重试；确认误报→改 .gitleaks.toml 白名单→重测（无运行时绕过）。\n" % detail)
        sys.exit(2)
    if r.returncode != 0:
        sys.stdout.write(u"密钥门：gitleaks 异常退出（code %s）——不放行。输出：%s\n"
                         % (r.returncode, (r.stderr or r.stdout or u"")[:500]))
        sys.exit(2)
    sys.exit(0)

main()
