# -*- coding: utf-8 -*-
"""H2 官方完成门（Stop × 完成词 matcher）—— 声称完成但无新鲜验证记录 → exit 2 拒停止。

契约（官方 diagnosing-hooks）：Stop 可拒绝停止并要求继续（最多 3 次，官方机制）。
判定（Q3 拍板 MVP）：回复（payload 全文，校准后可收紧）含完成词，且
<项目>/.verify/last-run.txt 最近 30 分钟内有更新 → 放行；否则拦截。
否定词（未完成/没完成/尚未/还没/未通过…）不拦。
诚实声明：这是启发式闸，留概率残留——跑通后按误杀/漏杀记录迭代。
模板化自 agents-learning 实验田（2026-12-23 教学轮 34 六步验收全 GREEN 版）。
"""
import sys, os, re, json, time, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PAYLOAD_LOG = os.path.join(HERE, "_payload_stop.log")  # 校准用
DONE_RE = re.compile(r"完成|通过|修好|全绿|DONE")
NEG_RE = re.compile(u"未完成|没完成|尚未|还没完成|没通过|未通过|未修复|没修好")
WINDOW_SEC = 30 * 60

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
    # MVP 口径：在 payload 全文（JSON 文本）里找完成词/否定词；字段名以实测校准后收紧
    text = raw if isinstance(raw, str) else ""
    if NEG_RE.search(text):
        sys.exit(0)
    if not DONE_RE.search(text):
        sys.exit(0)

    project_dir = os.environ.get("ZCODE_PROJECT_DIR") or os.getcwd()
    verify_file = os.path.join(project_dir, ".verify", "last-run.txt")
    fresh = False
    try:
        if os.path.isfile(verify_file) and (time.time() - os.path.getmtime(verify_file)) <= WINDOW_SEC:
            fresh = True
    except Exception:
        pass
    if fresh:
        sys.exit(0)

    sys.stdout.write(
        u"完成门：回复声称完成，但没有近 30 分钟的验证记录（.verify/last-run.txt）。\n"
        u"先跑 bash .zcode/hooks/verify.sh 并把输出 tee 到 .verify/last-run.txt，再收尾；\n"
        u"没验证的部分如实写「未验证」。\n")
    sys.exit(2)

main()
