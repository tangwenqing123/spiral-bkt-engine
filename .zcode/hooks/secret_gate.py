# -*- coding: utf-8 -*-
"""H1 密钥扫描门（PreToolUse × Bash）—— 拦 git push/commit，gitleaks 扫描，命中 exit 2。

契约（官方 diagnosing-hooks）：exit 0=放行 / 2=阻断 / 其他非零=报错；阻断理由写 stderr（PreToolUse 被拒时平台只回显 stderr，2026-12-23 实测）。
无运行时绕过（Q5 拍板）：误杀的唯一修复路径=改本脚本白名单→重测。
扫描载体（Q2 拍板）：gitleaks，本机固定路径（2026-12-23 实测 8.30.1 在场）。
commit 扫暂存区（gitleaks protect --staged），push 扫全历史（gitleaks detect）。
命令形状让「扫到的集合」≠「进历史的内容」时直接拦、提示拆开（漏杀第二案，见 shape_problem）。
"""
import sys, os, re, json, subprocess, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PAYLOAD_LOG = os.path.join(HERE, "_payload_pretooluse.log")  # 校准用：每次 Bash 触发都留痕，稳定后可关
# 2026-12-23 验收发现漏杀样例：git -C <路径> commit 绕过旧正则 git\s+(push|commit)\b →
# 放宽为「git 与 push/commit 同现即进形状判定」（漏杀=密钥进历史；只读命令里提到 git commit 不拦，见 shape_problem）
GIT_RE = re.compile(r"\bgit\b[^\n]*\b(push|commit)\b")
# 固定常量：不拼接任何来自 payload 的内容进命令行（Mimosa 建议：参数列表、不拼 shell 字符串）
GITLEAKS = r"C:\Users\25714\bin\gitleaks.exe"

# ── 漏杀第二案（2026-12-23 教学轮 37）：门在命令执行前扫描，扫的是「此刻已暂存」的内容 ──
# 命令形状让「扫到的集合」≠「进历史的内容」时，扫描只是空集上的零命中 → 按「不可验证=不放行」拦，提示拆开。
ACTION_GIT = ("commit", "push")
READONLY_GIT = ("status", "log", "diff", "show", "rev-parse", "ls-files", "describe", "grep",
                "shortlog", "cat-file", "ls-tree", "blame")
READONLY_CMD = ("cd", "echo", "ls", "cat", "head", "tail", "wc", "pwd", "true", "gitleaks",
                "grep", "which", "sort", "uniq", "test")
GIT_GLOBAL_WITH_VALUE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env")
AUTO_STAGE_FLAGS = ("--all", "--include", "--only", "--pathspec-from-file")
SEG_SPLIT = re.compile(r"&&|\|\||[;|&\n]")
REDIRECT = re.compile(r"[0-9]*&?>{1,2}\s*&?[0-9]*\S*")
CLUSTER = re.compile(r"^-[A-Za-z]+$")

def strip_quotes_and_comments(cmd):
    """引号里的内容换成占位符 Q（提交信息里的 git/add 等词不参与判断），# 注释整段去掉。"""
    out = []; quote = None; i = 0
    while i < len(cmd):
        c = cmd[i]
        if quote == '"':
            if c == "\\" and i + 1 < len(cmd):
                i += 2; continue
            if c == '"':
                quote = None
            i += 1; continue
        if quote == "'":
            if c == "'":
                quote = None
            i += 1; continue
        if c in "\"'":
            quote = c; out.append(" Q "); i += 1; continue
        out.append(c); i += 1
    text = "".join(out).split("<<", 1)[0]  # heredoc 正文（如 -F - 的提交信息）不参与判断
    return re.sub(r"(?m)(^|\s)#.*$", r"\1 ", text)

def segment_words(seg):
    """一段命令的词序列：括号与 VAR= 前缀不参与。"""
    words = re.sub(r"[(){}!]", " ", seg).split()
    while words and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]) or words[0] in ("command", "builtin")):
        words = words[1:]
    if words:
        base = words[0].rsplit("/", 1)[-1].lower()
        words[0] = base[:-4] if base.endswith(".exe") else base
    return words

def git_subcommand(words):
    """git 之后的子命令（跳过全局选项及其取值）。"""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in GIT_GLOBAL_WITH_VALUE else 1
    return words[i].lower() if i < len(words) else ""

def shape_problem(cmd):
    """命令形状让扫描集合≠提交内容时返回拦截理由；可扫描返回 None。"""
    actions = []
    for seg in SEG_SPLIT.split(REDIRECT.sub(" ", strip_quotes_and_comments(cmd))):
        words = segment_words(seg)
        if not words:
            continue
        if words[0] == "git":
            sub = git_subcommand(words)
            if sub in ACTION_GIT:
                actions.append((sub, words)); continue
            if sub not in READONLY_GIT:
                return (u"密钥门：这条命令在提交之外还会动仓库（git %s）——门在命令执行前扫描，扫不到它随后改动的暂存区，已拦。"
                        u"把改索引、动仓库的命令和 git commit/push 拆成两次工具调用（先单独 git add，再单独 git commit）。\n" % sub)
        elif words[0] not in READONLY_CMD:
            return (u"密钥门：git commit/push 和「%s」串在同一条命令里——门在命令执行前扫描，看不到它会不会改暂存区"
                    u"（git 命令写在引号里交给别的程序执行时同理），已拦。拆成两次工具调用，让提交单独成一条命令。\n" % words[0])
    if len(actions) > 1:
        return u"密钥门：同一条命令里有 %d 次 commit/push——门只能扫到执行前的状态，已拦。一次提交单独一条命令。\n" % len(actions)
    sub, words = actions[0] if actions else ("", [])
    for w in words[1:]:
        if w == "--" or w.split("=")[0] in AUTO_STAGE_FLAGS or (CLUSTER.match(w) and any(ch in w[1:] for ch in "aio")):
            return (u"密钥门：这条 commit 自带暂存语义（%s）——提交时才暂存的内容门扫不到，已拦。"
                    u"先单独 git add，再单独 git commit。\n" % w)
    return None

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

    reason = shape_problem(cmd or "")
    if reason:
        sys.stderr.write(reason)  # 命令形状不可扫描：扫了也是空集，不放行
        sys.exit(2)

    project_dir = os.environ.get("ZCODE_PROJECT_DIR") or os.getcwd()
    if not os.path.isdir(os.path.join(project_dir, ".git")):
        # 不可验证=不放行（无逃生门）
        sys.stderr.write(u"密钥门：目标目录不是 git 仓库，无法扫描——git push/commit 已拦（先确认在正确的仓库里）。\n")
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
        sys.stderr.write(u"密钥门：扫描器运行失败（%s）——不放行。\n" % e)
        sys.exit(2)

    if r.returncode == 1:
        detail = (r.stdout or r.stderr or u"")[:1500]
        sys.stderr.write(
            u"密钥门：扫描命中疑似密钥，git 操作已拦。\n%s\n"
            u"处理：密钥只放 .env 不入库，清理后重试；确认误报→改 .gitleaks.toml 白名单→重测（无运行时绕过）。\n" % detail)
        sys.exit(2)
    if r.returncode != 0:
        sys.stderr.write(u"密钥门：gitleaks 异常退出（code %s）——不放行。输出：%s\n"
                         % (r.returncode, (r.stderr or r.stdout or u"")[:500]))
        sys.exit(2)
    sys.exit(0)

main()
