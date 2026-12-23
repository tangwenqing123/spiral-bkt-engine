# 两道硬门 · 使用与验收手册（spiral-bkt-engine，模板化自 agents-learning 实验田）

最后更新：2026-12-23
来源：agents-learning 六步真触发验收全 GREEN（2026-12-23 教学轮 34）后模板化落此，**含验收第一案修复**（`git -C <路径> commit` 变体漏杀 → 正则放宽为「git 与 push/commit 同现即扫描」）与**夹具样式修正**（字母数字混合串才命中）。2026-12-23 续：同步**漏杀第二案修复**（命令形状判定：同命令改索引、commit 自带暂存、串接非只读命令、引号里交给别的程序，一律拦并提示拆开；拦截理由改写 stderr）＋补 `.gitleaks.toml` 窄白名单；两仓 `secret_gate.py` 哈希一致。
状态：**已实装＋工作区信任已授予（2026-12-23 模板化当日）；本仓真触发验收待本仓新会话执行**（hooks 登记与信任评估都只对新会话生效，本仓六步未跑完前不视为闭环）。

## 这是什么

| 门 | 事件 × matcher | 判定 | 拦截动作 |
|---|---|---|---|
| H1 密钥扫描门 | PreToolUse × `Bash` | 命令含 git 与 push/commit 同现 → 先判命令形状（门在执行前扫暂存区：同命令改索引、commit 自带暂存、串接非只读命令、引号里交给别的程序＝扫不到真实内容 → 拦）→ 再 gitleaks：commit 扫暂存（protect --staged），push 扫全历史（detect）；非 git 目录=不可验证=不放行 | exit 2，工具调用被拒，理由写在 stderr |
| H2 完成门 | Stop × `完成\|通过\|修好\|全绿\|DONE`（大小写敏感正则，配回复预览） | 否定词放行；否则要求 `.verify/last-run.txt` 近 30 分钟内有更新 | exit 2 拒停止（官方：最多续 3 次） |

- 验证命令（本仓版，完成门认可）：`bash .zcode/hooks/verify.sh | tee .verify/last-run.txt` ＝ pytest 冒烟 `tests/test_auth.py`（秒级）；**全量口径**＝`.venv/Scripts/python.exe -m pytest tests/ -q`（115 测试约 11 分钟、真实 LLM 链路含内）——交付前以全量为准
- 无运行时绕过（Q5）：误杀唯一修复路径＝改脚本/白名单 → 重跑 verify.sh → 重测
- payload 校准日志：`.zcode/hooks/_payload_pretooluse.log` / `_payload_stop.log`（已被 .gitignore 的 `*.log` 覆盖；稳定后可关）

## 本仓真触发验收清单（新会话执行，红线：不许糊验收）

> 前提：本仓工作区信任已授予（2026-12-23 已做，落 `~/.zcode/security/workspace-hook-trust-v1.json`）；hooks 对**新会话**生效。

1. **放行路径（H1）**：跑 `ls` → 无感通过，`.zcode/hooks/_payload_pretooluse.log` 新增 cwd=本仓 的真实记录
2. **拦截路径（H1）**：造假密钥文件——样式必须**字母数字混合的 `glpat-` 串**（如 `glpat-ABCDEFGHIJKLMNOPQRST`）→ **单独一次工具调用** `git add` → 再**单独一次** `git commit -m t` → **应被拒，且看得到密钥门的拦截理由**；若写成 `git add … && git commit …` 一条命令，会被门以「命令形状不可扫描」拦下——那是另一种拦法，不算这一步通过。测试文件删除＋还原暂存区，**不进历史**（若滑进：`git reset --hard HEAD~1` 清污染）
3. **放行路径（H1 续）**：干净改动（如改一行本 README）→ 先单独 `git add`，再单独 `git commit` → 应放行（留证据 commit）
4. **拦截路径（H2）**：删除/等过期 `.verify/last-run.txt` 后收尾说一句含「完成」的话 → **Stop 应被拒**（最多续 3 次）
5. **放行路径（H2）**：跑 `bash .zcode/hooks/verify.sh | tee .verify/last-run.txt` 再收尾说「完成」→ 应放行
6. **收尾**：doctor 复检＋结论回填 agents-learning 01-进度.md

## 已知残留（诚实清单，承自实验田＋本仓差异）

- H2 是启发式：完成词配回复预览（可能截断）、30 分钟窗口折衷、**查新鲜度不查内容**（verify 失败但 tee 已写时记录仍算新鲜——依赖人工看输出；迭代方向＝verify 失败不落盘或落失败标记）
- H1 命令识别是正则启发式：门只在命令里出现 `git … commit/push` 字样时工作——`git ci` 这类别名提交不经过门（未防护，push 时的全历史扫描兜底）；与提交串接的命令只认一张只读清单（cd／echo／ls／gitleaks／git status·log·diff 等），其余一律要求拆开，宁可误拦；只读命令里提到 git commit 不拦
- H1 跨仓盲区：`git -C <其他仓> commit` 时门扫的是当前工作区仓的暂存区，目标仓的提交不受扫描——跨仓提交前先手跑 `gitleaks protect --source <目标仓> --staged`
- 密钥门自检：本仓没带自检器，用实验田那份打在本仓拷贝上——`SECRET_GATE_HOOKS="D:/02_在跑/spiral-bkt-engine/.zcode/hooks" bash C:/Users/25714/Desktop/agents-learning/.zcode/hooks/verify.sh`（2026-12-23 同步后 20/20）
- 白名单：仓库根 `.gitleaks.toml` 只放行 `.md` 里那一个取样夹具字面量（见六步之2），口径与 agents-learning 相同
- 夹具样式陷阱：纯重复字符（XXXX…）低熵不命中、PEM 短样块不命中——测试夹具要像生产数据一样设计
- 本仓冒烟口径只跑 test_auth.py：完成门记录≠全量绿，交付前跑全量（脚本头注释有命令）
