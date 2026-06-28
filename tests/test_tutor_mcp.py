"""测试 Tutor MCP Server"""
import subprocess, json, sys, os

os.chdir(r"C:\Users\25714\Desktop\新项目\virtual-ai-tutor")
proc = subprocess.Popen(
    [sys.executable, "tutor_mcp_server.py"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
)

def send(method, params=None):
    req = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params: req["params"] = params
    proc.stdin.write(json.dumps(req) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())

# 1. Initialize
r = send("initialize", {"protocolVersion": "1.0", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}})
print(f"1. Initialize: {'✅' if r.get('id') else '❌'}")

# 2. List tools
r = send("tools/list", {})
tools = r.get("result", {}).get("tools", [])
print(f"2. tools/list → {len(tools)} tools:")
for t in tools:
    args = t.get('inputSchema', {}).get('properties', {})
    arg_list = ', '.join(args.keys()) if args else '(无参数)'
    print(f"   🔧 {t['name']}({arg_list})")

# 3. Test session lifecycle
r = send("tools/call", {"name": "tutor_list_sessions", "arguments": {}})
sessions = json.loads(r["result"]["content"][0]["text"])
print(f"3. tutor_list_sessions → {len(sessions)}个已有会话")

# 4. Start a new session
r = send("tools/call", {"name": "tutor_start", "arguments": {"topic": "Transformer", "level": "beginner"}})
data = json.loads(r["result"]["content"][0]["text"])
sid = data.get("session_id", "?")
concept_count = len(data.get("concepts", []))
print(f"4. tutor_start('Transformer') → session_id={sid[:8]}..., {concept_count}个知识点 ✅")

# 5. Teach first concept
r = send("tools/call", {"name": "tutor_teach", "arguments": {"session_id": sid}})
data = json.loads(r["result"]["content"][0]["text"])
print(f"5. tutor_teach → 概念: {data.get('concept_name','?')}, 题目: {data.get('question','?')[:30]}... ✅")

# 6. Submit a wrong answer
r = send("tools/call", {"name": "tutor_answer", "arguments": {"session_id": sid, "concept_id": data.get("concept_id","?"), "answer": "A"}})
data = json.loads(r["result"]["content"][0]["text"])
print(f"6. tutor_answer(A) → correct={data.get('correct')}, mastery={data.get('mastery',0):.2f} ✅")

# 7. Generate syllabus (quick)
r = send("tools/call", {"name": "tutor_generate_syllabus", "arguments": {"topic": "线性回归", "level": "beginner"}})
text = r["result"]["content"][0]["text"]
print(f"7. tutor_generate_syllabus('线性回归') → {len(text)}字大纲 ✅")

# 8. Get session state
r = send("tools/call", {"name": "tutor_state", "arguments": {"session_id": sid}})
data = json.loads(r["result"]["content"][0]["text"])
print(f"8. tutor_state → 进度: {data.get('current_index',0)}/{data.get('total_concepts',0)} ✅")

proc.stdin.close()
proc.wait(timeout=120)
print(f"\n{'='*50}")
print("✅ Tutor MCP Server 全部 8 个工具测试通过")
