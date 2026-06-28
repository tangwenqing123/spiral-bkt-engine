"""
Virtual AI Tutor - FastAPI Backend

Serves the frontend and provides API endpoints for the AI tutor.
"""

from fastapi import FastAPI, Depends, HTTPException, status, Header
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uvicorn
from datetime import datetime
from agent import generate_syllabus, generate_lesson
from tutor_engine import engine
from storage import list_sessions, load_session, get_session_concepts, get_session_answers, get_knowledge_edges, get_due_reviews, get_pending_reviews, verify_password, create_user_with_password, get_user, get_user_by_username, create_token, validate_token, revoke_token

app = FastAPI(title="Virtual AI Tutor")

# CORS - 允许本地开发
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件（不挂载在根路径，避免劫持 API 路由）
app.mount("/static", StaticFiles(directory="static"), name="static")


# ==================== 数据模型 ====================

class SyllabusRequest(BaseModel):
    topic: str
    level: str = "beginner"


class LessonRequest(BaseModel):
    topic: str
    level: str = "beginner"
    syllabus: str
    lesson_number: int = 1


# ==================== Tutor API Models ====================

class TutorStartRequest(BaseModel):
    topic: str
    level: str = "beginner"


class TutorTeachRequest(BaseModel):
    session_id: str


class TutorAnswerRequest(BaseModel):
    session_id: str
    concept_id: str
    answer: str


class TutorStateRequest(BaseModel):
    session_id: str


class AuthLoginRequest(BaseModel):
    username: str
    password: str


class AuthRegisterRequest(BaseModel):
    username: str
    password: str


# ==================== 认证依赖 ====================

async def get_current_user(authorization: Optional[str] = Header(None)) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的认证格式",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = parts[1]
    user_id = validate_token(token)

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="令牌无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_id


async def get_optional_user(authorization: Optional[str] = Header(None)) -> str:
    """可选认证：有 token 则解析用户，没有则返回 anonymous。"""
    if not authorization:
        return "anonymous"

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return "anonymous"

    token = parts[1]
    user_id = validate_token(token)
    return user_id if user_id else "anonymous"


# ==================== API 路由 ====================

@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok"}


@app.post("/api/syllabus")
async def api_syllabus(req: SyllabusRequest):
    """生成教学大纲"""
    try:
        syllabus = generate_syllabus(req.topic, req.level)
        return {"syllabus": syllabus}
    except Exception as e:
        return {"error": f"生成大纲失败: {str(e)}"}


@app.post("/api/lesson")
async def api_lesson(req: LessonRequest):
    """生成课程内容"""
    try:
        lesson = generate_lesson(req.topic, req.level, req.syllabus, req.lesson_number)
        return {"lesson": lesson}
    except Exception as e:
        return {"error": f"生成课程失败: {str(e)}"}


# ==================== Tutor API Routes ====================

@app.post("/api/tutor/start")
async def api_tutor_start(req: TutorStartRequest, user_id: str = Depends(get_optional_user)):
    """开始一个新的学习会话"""
    try:
        result = engine.start_session(req.topic, req.level, user_id)
        return result
    except Exception as e:
        return {"error": f"启动会话失败: {str(e)}"}


@app.post("/api/tutor/teach")
async def api_tutor_teach(req: TutorTeachRequest, user_id: str = Depends(get_optional_user)):
    """获取当前知识点的教学内容"""
    try:
        result = engine.teach(req.session_id)
        return result
    except Exception as e:
        return {"error": f"获取教学失败: {str(e)}"}


@app.post("/api/tutor/answer")
async def api_tutor_answer(req: TutorAnswerRequest, user_id: str = Depends(get_optional_user)):
    """提交答案并更新掌握度"""
    try:
        result = engine.answer(req.session_id, req.concept_id, req.answer)
        return result
    except Exception as e:
        return {"error": f"处理答案失败: {str(e)}"}


@app.get("/api/tutor/state")
async def api_tutor_state(session_id: str, user_id: str = Depends(get_optional_user)):
    """获取会话状态"""
    try:
        result = engine.get_state(session_id)
        return result
    except Exception as e:
        return {"error": f"获取状态失败: {str(e)}"}


@app.get("/api/tutor/sessions")
async def api_tutor_sessions(user_id: str = Depends(get_current_user)):
    """获取用户已保存的会话列表"""
    try:
        sessions = list_sessions(user_id)
        return {"sessions": sessions}
    except Exception as e:
        return {"error": f"获取会话列表失败: {str(e)}"}


class TutorResumeRequest(BaseModel):
    session_id: str


@app.post("/api/tutor/resume")
async def api_tutor_resume(req: TutorResumeRequest, user_id: str = Depends(get_current_user)):
    """恢复指定会话"""
    try:
        session_data = load_session(req.session_id)
        if not session_data:
            return {"error": "会话不存在"}

        result = engine.resume_session(session_data)
        return result
    except Exception as e:
        return {"error": f"恢复会话失败: {str(e)}"}


@app.get("/api/report")
async def api_report(session_id: str, user_id: str = Depends(get_current_user)):
    """生成学习报告"""
    try:
        session = load_session(session_id)
        if not session:
            return {"error": "会话不存在", "status": 404}

        concepts_list = session.get("concepts", [])
        mastery_dict = session.get("mastery", {})
        answers = get_session_answers(session_id)

        concept_breakdown = []
        strengths = []
        weaknesses = []
        mastered_count = 0
        total_mastery = 0.0

        for concept in concepts_list:
            concept_id = concept.get("concept_id", "")
            m = mastery_dict.get(concept_id, 0.0)
            is_mastered = m >= 0.8
            if is_mastered:
                mastered_count += 1
            total_mastery += m

            attempts = sum(1 for a in answers if a["concept_id"] == concept_id)

            concept_breakdown.append({
                "name": concept.get("name", ""),
                "mastery": m,
                "is_mastered": is_mastered,
                "attempt_count": attempts,
            })

            if m >= 0.8:
                strengths.append({
                    "name": concept.get("name", ""),
                    "mastery": m,
                })
            elif m < 0.5:
                weaknesses.append({
                    "name": concept.get("name", ""),
                    "mastery": m,
                })

        concept_breakdown.sort(key=lambda x: x["mastery"])

        total_concepts = len(concepts_list)
        overall_mastery_avg = total_mastery / total_concepts if total_concepts > 0 else 0.0
        completion_rate = mastered_count / total_concepts if total_concepts > 0 else 0.0

        created_at = session.get("created_at", "")
        updated_at = session.get("updated_at", "")
        duration = ""
        try:
            if created_at:
                created_dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                duration = str(datetime.now() - created_dt)
        except:
            pass

        topic = session.get("topic", "")
        nodes = []
        edges = []
        if topic:
            kg_edges = get_knowledge_edges(topic)
            for concept in concepts_list:
                concept_id = concept.get("concept_id", "")
                m = mastery_dict.get(concept_id, 0.0)
                nodes.append({
                    "id": concept_id,
                    "name": concept.get("name", ""),
                    "mastery": m,
                    "is_mastered": m >= 0.8,
                })
            for edge in kg_edges:
                edges.append({
                    "source": edge["source_concept"],
                    "target": edge["target_concept"],
                    "relation": "prerequisite",
                })

        recommendations = []
        if weaknesses:
            recommendations.append("建议复习以下概念以巩固基础：" + ", ".join(w["name"] for w in weaknesses))

            weak_concept_ids = set()
            for concept in concepts_list:
                concept_id = concept.get("concept_id", "")
                if mastery_dict.get(concept_id, 0.0) < 0.5:
                    weak_concept_ids.add(concept_id)

            for edge in edges:
                if edge["target"] in weak_concept_ids and edge["source"] not in weak_concept_ids:
                    source_name = next((n["name"] for n in nodes if n["id"] == edge["source"]), edge["source"])
                    target_name = next((n["name"] for n in nodes if n["id"] == edge["target"]), edge["target"])
                    recommendations.append(f"在学习「{target_name}」前，建议先掌握其前置概念「{source_name}」")

        if mastered_count == total_concepts and total_concepts > 0:
            recommendations.append("恭喜！所有概念已掌握，建议学习新主题。")

        return {
            "summary": {
                "topic": topic,
                "level": session.get("level", ""),
                "status": session.get("status", ""),
                "total_concepts": total_concepts,
                "mastered_count": mastered_count,
                "completion_rate": round(completion_rate * 100, 2),
                "overall_mastery_avg": round(overall_mastery_avg, 4),
                "created_at": created_at,
                "updated_at": updated_at,
                "duration": duration,
            },
            "concept_breakdown": concept_breakdown,
            "strengths": strengths,
            "weaknesses": weaknesses,
            "knowledge_graph": {
                "nodes": nodes,
                "edges": edges,
            },
            "recommendations": recommendations,
        }
    except Exception as e:
        return {"error": f"生成报告失败: {str(e)}"}


@app.get("/")
async def root():
    """首页（需要用户登录）"""
    return FileResponse("static/index.html")


@app.get("/login")
async def login_page():
    """登录页面"""
    return FileResponse("static/login.html")


@app.get("/report")
async def report_page():
    """学习报告页面"""
    return FileResponse("static/report.html")


@app.post("/api/auth/login")
async def api_auth_login(req: AuthLoginRequest):
    """用户登录"""
    try:
        user_id = verify_password(req.username, req.password)
        if user_id:
            user = get_user(user_id)
            username = user.get("name", "") if user else ""
            token = create_token(user_id, username)
            return {
                "success": True,
                "user_id": user_id,
                "username": username,
                "token": token,
            }
        return {"success": False, "error": "用户名或密码错误"}
    except Exception as e:
        return {"success": False, "error": f"登录失败: {str(e)}"}


@app.post("/api/auth/register")
async def api_auth_register(req: AuthRegisterRequest):
    """用户注册"""
    try:
        if len(req.username) < 3:
            return {"success": False, "error": "用户名至少需要3个字符"}
        if len(req.password) < 6:
            return {"success": False, "error": "密码至少需要6个字符"}

        user_id = create_user_with_password(req.username, req.password)
        if user_id:
            token = create_token(user_id, req.username)
            return {"success": True, "user_id": user_id, "username": req.username, "token": token}
        return {"success": False, "error": "用户名已存在"}
    except Exception as e:
        return {"success": False, "error": f"注册失败: {str(e)}"}


@app.post("/api/auth/logout")
async def api_auth_logout(authorization: Optional[str] = Header(None)):
    """用户退出"""
    try:
        if authorization and authorization.startswith("Bearer "):
            token = authorization[7:]
            revoke_token(token)
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": f"退出失败: {str(e)}"}


@app.get("/api/auth/user")
async def api_auth_user(user_id: str = Depends(get_current_user)):
    """获取用户信息"""
    try:
        user = get_user(user_id)
        if user:
            return {"user_id": user_id, "username": user.get("name", "")}
        return {"error": "用户不存在"}
    except Exception as e:
        return {"error": f"获取用户信息失败: {str(e)}"}


@app.get("/api/reviews/due")
async def api_reviews_due(user_id: str = Depends(get_current_user)):
    """获取用户所有到期的复习项"""
    try:
        reviews = get_due_reviews(user_id)
        return {
            "user_id": user_id,
            "due_reviews": reviews,
            "count": len(reviews),
        }
    except Exception as e:
        return {"error": f"获取到期复习失败: {str(e)}"}


@app.get("/api/reviews/pending")
async def api_reviews_pending(session_id: str, user_id: str = Depends(get_current_user)):
    """获取某会话所有待复习项"""
    try:
        reviews = get_pending_reviews(session_id)
        return {
            "session_id": session_id,
            "pending_reviews": reviews,
            "count": len(reviews),
        }
    except Exception as e:
        return {"error": f"获取待复习项失败: {str(e)}"}


# ==================== 启动 ====================

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
