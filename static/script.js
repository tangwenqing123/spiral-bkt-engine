/**
 * Virtual AI Tutor - Frontend Logic
 */

document.addEventListener('DOMContentLoaded', () => {
    // ===== User Auth =====
    const authToken = localStorage.getItem('auth_token');
    const user_id = localStorage.getItem('user_id');
    const username = localStorage.getItem('username');
    
    if (!authToken || !user_id) {
        window.location.href = '/login';
        return;
    }
    
    // ===== State =====
    const state = {
        user_id: user_id,
        authToken: authToken,
        topic: '',
        level: 'beginner',
        syllabus: '',
        currentLesson: 1,
        tutorSessionId: null,
        currentConceptId: null,
        selectedAnswer: null,
        originalConceptIndex: null,
    };

    // ===== DOM Elements =====
    const $ = (id) => document.getElementById(id);
    const el = {
        topic: $('topic'),
        level: $('level'),
        btnGenerate: $('btn-generate'),
        btnStart: $('btn-start'),
        btnNext: $('btn-next'),
        btnReset: $('btn-reset'),
        btnBack1: $('btn-back-1'),
        step1: $('step1'),
        step2: $('step2'),
        step3: $('step3'),
        step4: $('step4'),
        syllabusContent: $('syllabus-content'),
        syllabusMeta: $('syllabus-meta'),
        lessonContent: $('lesson-content'),
        lessonNumber: $('lesson-number'),
        errorBox: $('error-box'),
        errorText: $('error-text'),
        errorClose: $('error-close'),
        btnInteractive: $('btn-interactive'),
        tutorProgress: $('tutor-progress'),
        tutorConcepts: $('tutor-concepts'),
        tutorKnowledgeGraph: $('knowledge-graph-container'),
        tutorLoading: $('tutor-loading'),
        tutorExplanation: $('tutor-explanation'),
        tutorQuiz: $('tutor-quiz'),
        tutorQuestion: $('tutor-question'),
        tutorChoices: $('tutor-choices'),
        btnSubmitAnswer: $('btn-submit-answer'),
        tutorFeedback: $('tutor-feedback'),
        tutorFeedbackContent: $('tutor-feedback-content'),
        tutorMastery: $('tutor-mastery'),
        tutorActions: $('tutor-actions'),
        btnNextConcept: $('btn-next-concept'),
        btnRetry: $('btn-retry'),
        tutorComplete: $('tutor-complete'),
        btnExitTutor: $('btn-exit-tutor'),
        btnRestartTutor: $('btn-restart-tutor'),
        btnSaveExit: $('btn-save-exit'),
        btnViewReport: $('btn-view-report'),
        reviewSection: $('review-section'),
        reviewList: $('review-list'),
        healthWarning: $('health-warning'),
        userInfo: $('user-info'),
        currentUsername: $('current-username'),
        btnLogout: $('btn-logout'),
        dashboard: $('dashboard'),
        sessionsGrid: $('sessions-grid'),
        noSessions: $('no-sessions'),
        newSessionForm: $('new-session-form'),
        btnNewSession: $('btn-new-session'),
        btnCloseForm: $('btn-close-form'),
        btnStartFirst: $('btn-start-first'),
        btnBackDashboard: $('btn-back-dashboard'),
        btnBack2: $('btn-back-2'),
        statsSection: $('stats-section'),
        statTotal: $('stat-total'),
        statMastered: $('stat-mastered'),
        statPercent: $('stat-percent'),
    };

    // ===== Utility Functions =====

    function showError(msg, autoHideSeconds = 3) {
        let icon = '❌';
        if (msg.includes('网络') || msg.includes('请求失败')) {
            icon = '⚠️';
        } else if (msg.includes('建议') || msg.includes('提示')) {
            icon = '💡';
        }
        
        el.errorText.textContent = `${icon} ${msg}`;
        el.errorBox.style.display = 'flex';
        el.errorBox.classList.remove('error-shake');
        void el.errorBox.offsetWidth;
        el.errorBox.classList.add('error-shake');
        
        if (autoHideSeconds > 0) {
            setTimeout(() => {
                hideError();
            }, autoHideSeconds * 1000);
        }
        
        el.errorBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    function hideError() {
        el.errorBox.style.display = 'none';
        el.errorBox.classList.remove('error-shake');
    }

    function setLoading(btnEl, loading) {
        const text = btnEl.querySelector('.btn-text');
        const loader = btnEl.querySelector('.btn-loader');
        if (loading) {
            text.style.display = 'none';
            loader.style.display = 'inline-block';
            btnEl.disabled = true;
        } else {
            text.style.display = 'inline';
            loader.style.display = 'none';
            btnEl.disabled = false;
        }
    }

    function showStep(step) {
        const steps = [el.step2, el.step3, el.step4];
        const currentStep = steps.find(s => s.style.display === 'block');
        
        if (currentStep) {
            currentStep.classList.add('step-leaving');
            setTimeout(() => {
                currentStep.style.display = 'none';
                currentStep.classList.remove('step-leaving');
                
                if (step) {
                    step.style.display = 'block';
                    step.classList.add('step-entering');
                    setTimeout(() => {
                        step.classList.remove('step-entering');
                    }, 300);
                    step.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            }, 300);
        } else {
            steps.forEach(s => s.style.display = 'none');
            el.dashboard.style.display = 'none';
            el.newSessionForm.style.display = 'none';
            el.statsSection.style.display = 'none';
            if (step) {
                step.style.display = 'block';
                step.classList.add('step-entering');
                setTimeout(() => {
                    step.classList.remove('step-entering');
                }, 300);
                step.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
        }
    }

    function showDashboard() {
        const steps = [el.step2, el.step3, el.step4];
        const currentStep = steps.find(s => s.style.display === 'block');
        
        if (currentStep) {
            currentStep.classList.add('step-leaving');
            setTimeout(() => {
                currentStep.style.display = 'none';
                currentStep.classList.remove('step-leaving');
                el.newSessionForm.style.display = 'none';
                el.dashboard.style.display = 'block';
                el.statsSection.style.display = 'block';
                el.dashboard.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }, 300);
        } else {
            steps.forEach(s => s.style.display = 'none');
            el.newSessionForm.style.display = 'none';
            el.dashboard.style.display = 'block';
            el.statsSection.style.display = 'block';
            el.dashboard.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }

    function renderMarkdown(content) {
        if (typeof marked === 'undefined') {
            return `<div style="color:var(--red)">⚠️ Markdown 渲染库加载失败</div><pre>${content}</pre>`;
        }
        const html = marked.parse(content, { breaks: true, gfm: true });
        setTimeout(() => {
            if (typeof hljs !== 'undefined') {
                document.querySelectorAll('.markdown-body pre code').forEach(block => {
                    hljs.highlightElement(block);
                });
            }
        }, 50);
        return html;
    }

    // ===== API Functions =====

    async function apiPost(url, data) {
        const resp = await fetch(url, {
            method: 'POST',
            headers: { 
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + state.authToken
            },
            body: JSON.stringify(data)
        });
        if (!resp.ok) {
            let detail = '';
            try { const j = await resp.json(); detail = j.detail || ''; } catch {}
            if (resp.status === 401) {
                localStorage.removeItem('auth_token');
                localStorage.removeItem('user_id');
                localStorage.removeItem('username');
                window.location.href = '/login';
                throw new Error('登录已过期，请重新登录');
            }
            throw new Error(detail || `请求失败 (${resp.status})`);
        }
        return resp.json();
    }

    async function apiGet(url) {
        const resp = await fetch(url, {
            headers: {
                'Authorization': 'Bearer ' + state.authToken
            }
        });
        if (!resp.ok) {
            if (resp.status === 401) {
                localStorage.removeItem('auth_token');
                localStorage.removeItem('user_id');
                localStorage.removeItem('username');
                window.location.href = '/login';
                throw new Error('登录已过期，请重新登录');
            }
            throw new Error(`请求失败 (${resp.status})`);
        }
        return resp.json();
    }

    // ===== Review and Health Functions =====

    async function checkDueReviews() {
        try {
            const data = await apiGet('/api/reviews/due');
            const reviews = data.reviews || data.due_reviews || [];
            
            if (reviews.length > 0) {
                el.reviewList.innerHTML = reviews.map(r => `
                    <div class="review-item">
                        <div class="review-item-info">
                            <div class="review-item-name">${r.concept_name}</div>
                            <div class="review-item-time">上次复习: ${r.last_review_at || '从未复习'}</div>
                        </div>
                        <button class="review-item-btn" data-concept="${r.concept_id}" data-name="${r.concept_name}">去复习</button>
                    </div>
                `).join('');
                el.reviewSection.style.display = 'block';
                
                el.reviewList.querySelectorAll('.review-item-btn').forEach(btn => {
                    btn.addEventListener('click', async (e) => {
                        const conceptId = e.target.dataset.concept;
                        const conceptName = e.target.dataset.name;
                        await reviewConcept(conceptId, conceptName);
                    });
                });
            } else {
                el.reviewSection.style.display = 'none';
            }
        } catch {}
    }

    async function reviewConcept(conceptId, conceptName) {
        try {
            const data = await apiPost('/api/tutor/teach', {
                session_id: state.tutorSessionId,
                concept_id: conceptId
            });
            
            if (data.error) {
                throw new Error(data.error);
            }
            
            state.originalConceptIndex = null;
            state.currentConceptId = data.concept_id;
            
            const stateData = await apiGet(`/api/tutor/state?session_id=${state.tutorSessionId}`);
            renderKnowledgeGraph(stateData.concepts, stateData.mastery);
            
            el.tutorExplanation.innerHTML = `<h3>🔄 复习：${data.concept_name}</h3><p>${data.explanation}</p>`;
            el.tutorExplanation.style.display = 'block';
            
            el.tutorQuestion.textContent = data.question;
            el.tutorChoices.innerHTML = data.choices.map((choice, i) => {
                const letter = String.fromCharCode(65 + i);
                return `<button class="tutor-choice" data-answer="${letter}">${choice}</button>`;
            }).join('');
            
            el.tutorChoices.querySelectorAll('.tutor-choice').forEach(btn => {
                btn.addEventListener('click', () => {
                    el.tutorChoices.querySelectorAll('.tutor-choice').forEach(b => b.classList.remove('selected'));
                    btn.classList.add('selected');
                    state.selectedAnswer = btn.dataset.answer;
                    el.btnSubmitAnswer.disabled = false;
                });
            });
            
            el.tutorQuiz.style.display = 'block';
            el.btnSubmitAnswer.disabled = true;
            state.selectedAnswer = null;
            
            await checkHealth();
        } catch (err) {
            showError('复习失败：' + err.message);
        }
    }

    async function checkHealth() {
        try {
            const data = await apiGet(`/api/tutor/state?session_id=${state.tutorSessionId}`);
            const health = data.health || {};
            
            if (health.error_streak >= 5) {
                el.healthWarning.className = 'health-warning danger';
                el.healthWarning.innerHTML = `🚫 <strong>${health.highest_error_concept || '当前概念'}</strong> 连续答错${health.error_streak}次，建议暂停学习`;
                el.healthWarning.style.display = 'block';
            } else if (health.error_streak >= 3) {
                el.healthWarning.className = 'health-warning warning';
                el.healthWarning.innerHTML = `⚠️ <strong>${health.highest_error_concept || '当前概念'}</strong> 连续答错${health.error_streak}次，建议加练`;
                el.healthWarning.style.display = 'block';
            } else {
                el.healthWarning.style.display = 'none';
            }
        } catch {}
    }

    // ===== Step 1: Generate Syllabus =====

    async function generateSyllabus() {
        if (state.busy) return;
        hideError();

        const topic = el.topic.value.trim();
        const level = el.level.value;
        if (!topic) { showError('请输入学习主题'); el.topic.focus(); return; }

        state.busy = true;
        state.topic = topic;
        state.level = level;
        setLoading(el.btnGenerate, true);

        try {
            const data = await apiPost('/api/syllabus', { topic, level });
            if (!data.syllabus) throw new Error('返回数据异常');

            state.syllabus = data.syllabus;
            state.currentLesson = 1;

            el.syllabusContent.innerHTML = renderMarkdown(data.syllabus);
            el.syllabusMeta.textContent = `📌 ${topic} · ${level === 'beginner' ? '入门' : level === 'intermediate' ? '进阶' : '高级'}`;

            showStep(el.step2);
        } catch (err) {
            showError('生成大纲失败：' + err.message);
        } finally {
            state.busy = false;
            setLoading(el.btnGenerate, false);
        }
    }

    // ===== Step 2 → 3: Start Lesson =====

    async function startLesson(lessonNum) {
        if (state.busy) return;
        hideError();

        state.busy = true;
        setLoading(el.btnStart, true);

        try {
            const data = await apiPost('/api/lesson', {
                topic: state.topic,
                level: state.level,
                syllabus: state.syllabus,
                lesson_number: lessonNum
            });
            if (!data.lesson) throw new Error('返回数据异常');

            el.lessonContent.innerHTML = renderMarkdown(data.lesson);
            el.lessonNumber.textContent = `第 ${lessonNum} 课`;
            state.currentLesson = lessonNum;

            showStep(el.step3);
        } catch (err) {
            showError('生成课程失败：' + err.message);
        } finally {
            state.busy = false;
            setLoading(el.btnStart, false);
        }
    }

    async function nextLesson() {
        if (state.busy) return;
        hideError();

        const nextNum = state.currentLesson + 1;
        state.busy = true;
        setLoading(el.btnNext, true);

        try {
            const data = await apiPost('/api/lesson', {
                topic: state.topic,
                level: state.level,
                syllabus: state.syllabus,
                lesson_number: nextNum
            });
            if (!data.lesson) throw new Error('返回数据异常');

            el.lessonContent.innerHTML = renderMarkdown(data.lesson);
            el.lessonNumber.textContent = `第 ${nextNum} 课`;
            state.currentLesson = nextNum;
        } catch (err) {
            showError('生成课程失败：' + err.message);
        } finally {
            state.busy = false;
            setLoading(el.btnNext, false);
        }
    }

    // ===== Interactive Tutor Functions =====

    async function startInteractiveTeaching() {
        hideError();
        state.busy = true;

        try {
            const startData = await apiPost('/api/tutor/start', {
                topic: state.topic,
                level: state.level
            });

            if (startData.error) throw new Error(startData.error);

            state.tutorSessionId = startData.session_id;

            renderTutorProgress(startData.concepts, startData.mastery, 0);
            renderKnowledgeGraph(startData.concepts, startData.mastery);

            showStep(el.step4);

            await teach();
        } catch (err) {
            showError('启动交互式教学失败：' + err.message);
        } finally {
            state.busy = false;
        }
    }

    function renderTutorProgress(concepts, mastery, currentIndex) {
        el.tutorProgress.textContent = `${currentIndex + 1} / ${concepts.length}`;

        el.tutorConcepts.innerHTML = concepts.map((c, i) => {
            const m = mastery[c.concept_id] || 0;
            const isCurrent = i === currentIndex;
            const isMastered = m >= 0.8;
            const classes = ['tutor-concept-item'];
            if (isCurrent) classes.push('current');
            if (isMastered) classes.push('mastered');

            return `
                <div class="${classes.join(' ')}">
                    <span>${c.name}</span>
                    <div class="tutor-concept-progress">
                        <div class="tutor-concept-progress-bar" style="width:${m * 100}%"></div>
                    </div>
                    <span>${Math.round(m * 100)}%</span>
                </div>
            `;
        }).join('');
    }

    function renderKnowledgeGraph(concepts, mastery) {
        if (!concepts || concepts.length === 0) {
            el.tutorKnowledgeGraph.innerHTML = '<div style="text-align:center;color:var(--text-dim);padding:20px;">暂无知识图谱数据</div>';
            return;
        }

        const nodeWidth = 120;
        const nodeHeight = 50;
        const horizontalGap = 100;
        const verticalGap = 80;

        const cols = Math.min(concepts.length, 4);
        const rows = Math.ceil(concepts.length / cols);
        const totalWidth = cols * (nodeWidth + horizontalGap) - horizontalGap + 40;
        const totalHeight = rows * (nodeHeight + verticalGap) - verticalGap + 40;

        const nodePositions = concepts.map((c, i) => {
            const col = i % cols;
            const row = Math.floor(i / cols);
            return {
                concept_id: c.concept_id,
                x: 20 + col * (nodeWidth + horizontalGap) + nodeWidth / 2,
                y: 20 + row * (nodeHeight + verticalGap) + nodeHeight / 2
            };
        });

        function getMasteryClass(m) {
            if (m >= 0.8) return 'mastery-high';
            if (m >= 0.5) return 'mastery-medium';
            return 'mastery-low';
        }

        let svgContent = `
            <svg viewBox="0 0 ${totalWidth} ${totalHeight}" style="min-height:${totalHeight}px;">
                <defs>
                    <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
                        <polygon points="0 0, 10 3.5, 0 7" fill="var(--border)" />
                    </marker>
                </defs>
        `;

        for (let i = 0; i < concepts.length; i++) {
            const concept = concepts[i];
            const pos = nodePositions[i];
            const m = mastery[concept.concept_id] || 0;
            const masteryClass = getMasteryClass(m);
            const x = pos.x - nodeWidth / 2;
            const y = pos.y - nodeHeight / 2;

            svgContent += `
                <rect
                    class="graph-node ${masteryClass}"
                    x="${x}" y="${y}"
                    width="${nodeWidth}" height="${nodeHeight}"
                />
                <text class="graph-node-text" x="${pos.x}" y="${pos.y - 6}">
                    ${concept.name}
                </text>
                <text class="graph-node-text" x="${pos.x}" y="${pos.y + 10}" style="font-size:10px;fill:var(--text-dim);">
                    ${Math.round(m * 100)}%
                </text>
            `;
        }

        for (let i = 0; i < concepts.length; i++) {
            const concept = concepts[i];
            const dependencyIds = concept.dependency_ids || [];
            const targetPos = nodePositions[i];

            for (const depId of dependencyIds) {
                const depIndex = concepts.findIndex(c => c.concept_id === depId);
                if (depIndex !== -1) {
                    const sourcePos = nodePositions[depIndex];

                    const dx = targetPos.x - sourcePos.x;
                    const dy = targetPos.y - sourcePos.y;
                    const angle = Math.atan2(dy, dx);

                    const startX = sourcePos.x + (nodeWidth / 2) * Math.cos(angle);
                    const startY = sourcePos.y + (nodeHeight / 2) * Math.sin(angle);
                    const endX = targetPos.x - (nodeWidth / 2) * Math.cos(angle);
                    const endY = targetPos.y - (nodeHeight / 2) * Math.sin(angle);

                    svgContent += `
                        <line
                            class="graph-edge"
                            x1="${startX}" y1="${startY}"
                            x2="${endX}" y2="${endY}"
                        />
                    `;
                }
            }
        }

        svgContent += '</svg>';
        el.tutorKnowledgeGraph.innerHTML = svgContent;
    }

    async function teach() {
        hideError();
        state.busy = true;

        await checkDueReviews();
        await checkHealth();

        el.tutorLoading.style.display = 'flex';
        el.tutorExplanation.style.display = 'none';
        el.tutorQuiz.style.display = 'none';
        el.tutorFeedback.style.display = 'none';
        el.tutorActions.style.display = 'none';
        el.tutorComplete.style.display = 'none';

        const loadingMessages = [
            '正在准备教学内容...',
            '正在生成题目...',
            '马上就好...'
        ];
        let messageIndex = 0;
        const updateLoadingText = () => {
            el.tutorLoading.innerHTML = `
                <span class="spinner"></span>
                <span>${loadingMessages[messageIndex]}<span class="typing-dots"><span></span><span></span><span></span></span></span>
            `;
            messageIndex = (messageIndex + 1) % loadingMessages.length;
        };
        updateLoadingText();
        const loadingInterval = setInterval(updateLoadingText, 1500);

        try {
            const data = await apiPost('/api/tutor/teach', {
                session_id: state.tutorSessionId
            });

            if (data.error) {
                if (data.error.includes('completed')) {
                    el.tutorLoading.style.display = 'none';
                    el.tutorExplanation.style.display = 'none';
                    el.tutorQuiz.style.display = 'none';
                    el.tutorComplete.style.display = 'block';
                    return;
                }
                throw new Error(data.error);
            }

            state.currentConceptId = data.concept_id;

            const stateData = await apiGet(`/api/tutor/state?session_id=${state.tutorSessionId}`);
            renderKnowledgeGraph(stateData.concepts, stateData.mastery);

            el.tutorExplanation.innerHTML = `<h3>📚 ${data.concept_name}</h3><p>${data.explanation}</p>`;
            el.tutorExplanation.style.display = 'block';

            el.tutorQuestion.textContent = data.question;
            el.tutorChoices.innerHTML = data.choices.map((choice, i) => {
                const letter = String.fromCharCode(65 + i);
                return `<button class="tutor-choice" data-answer="${letter}">${choice}</button>`;
            }).join('');

            el.tutorChoices.querySelectorAll('.tutor-choice').forEach(btn => {
                btn.addEventListener('click', () => {
                    el.tutorChoices.querySelectorAll('.tutor-choice').forEach(b => b.classList.remove('selected'));
                    btn.classList.add('selected');
                    state.selectedAnswer = btn.dataset.answer;
                    el.btnSubmitAnswer.disabled = false;
                });
            });

            el.tutorQuiz.style.display = 'block';
            el.btnSubmitAnswer.disabled = true;
            state.selectedAnswer = null;

        } catch (err) {
            showError('获取教学内容失败：' + err.message);
        } finally {
            clearInterval(loadingInterval);
            el.tutorLoading.style.display = 'none';
            state.busy = false;
        }
    }

    async function submitAnswer() {
        if (!state.selectedAnswer || state.busy) return;
        hideError();
        state.busy = true;

        el.btnSubmitAnswer.disabled = true;

        try {
            const data = await apiPost('/api/tutor/answer', {
                session_id: state.tutorSessionId,
                concept_id: state.currentConceptId,
                answer: state.selectedAnswer
            });

            if (data.error) throw new Error(data.error);

            const isCorrect = data.correct;
            el.tutorFeedback.className = 'tutor-feedback ' + (isCorrect ? 'correct' : 'wrong') + ' slide-down';
            el.tutorFeedbackContent.innerHTML = `
                <div class="tutor-feedback-title">${isCorrect ? '✅ 回答正确！' : '❌ 回答错误'}</div>
                <div>${data.feedback}</div>
            `;

            el.tutorMastery.innerHTML = `
                <div>掌握度：${Math.round(data.mastery * 100)}% ${data.is_mastered ? '🎉' : ''}</div>
                <div class="tutor-mastery-bar">
                    <div class="tutor-mastery-fill" style="width:${data.mastery * 100}%"></div>
                </div>
            `;

            el.tutorFeedback.style.display = 'block';
            setTimeout(() => {
                el.tutorFeedback.classList.remove('slide-down');
            }, 300);

            if (!isCorrect) {
                const correctBtn = el.tutorChoices.querySelector(`[data-answer="${data.correct_answer}"]`);
                if (correctBtn) correctBtn.classList.add('correct');
            }

            el.tutorActions.style.display = 'flex';

            const currentIndex = data.current_index;
            const total = data.total_concepts;

            const stateData = await apiGet(`/api/tutor/state?session_id=${state.tutorSessionId}`);
            renderTutorProgress(stateData.concepts, stateData.mastery, currentIndex);
            renderKnowledgeGraph(stateData.concepts, stateData.mastery);

            if (data.recommended_action === 'completed') {
                el.tutorActions.style.display = 'none';
                el.tutorComplete.style.display = 'block';
            }

        } catch (err) {
            showError('提交答案失败：' + err.message);
        } finally {
            state.busy = false;
        }
    }

    async function nextConcept() {
        el.tutorFeedback.style.display = 'none';
        el.tutorActions.style.display = 'none';
        await teach();
    }

    async function retryConcept() {
        el.tutorFeedback.style.display = 'none';
        el.tutorActions.style.display = 'none';
        el.tutorChoices.querySelectorAll('.tutor-choice').forEach(b => {
            b.classList.remove('selected', 'correct', 'wrong');
        });
        state.selectedAnswer = null;
        el.btnSubmitAnswer.disabled = true;
        el.tutorQuiz.style.display = 'block';
    }

    // ===== Dashboard Functions =====

    async function loadSessions() {
        try {
            const data = await apiGet('/api/tutor/sessions');
            const sessions = data.sessions || [];
            
            if (sessions.length > 0) {
                await loadStats(sessions);
                renderSessionsGrid(sessions);
                el.sessionsGrid.style.display = 'grid';
                el.noSessions.style.display = 'none';
                el.newSessionForm.style.display = 'none';
            } else {
                el.sessionsGrid.style.display = 'none';
                el.noSessions.style.display = 'flex';
                el.newSessionForm.style.display = 'block';
                updateStats(0, 0, 0);
            }
        } catch (err) {
            console.error('加载会话失败:', err);
            el.sessionsGrid.style.display = 'none';
            el.noSessions.style.display = 'flex';
            updateStats(0, 0, 0);
        }
    }

    async function loadStats(sessions) {
        let totalConcepts = 0;
        let masteredConcepts = 0;
        
        for (const session of sessions) {
            try {
                const reportData = await apiGet(`/api/report?session_id=${session.id}`);
                const report = reportData.report || {};
                const total = report.total_concepts || session.total_concepts || 0;
                const mastered = report.mastered_count || 0;
                
                totalConcepts += total;
                masteredConcepts += mastered;
                
                session.mastery = total > 0 ? Math.round((mastered / total) * 100) : 0;
            } catch {
                session.mastery = 0;
            }
        }
        
        const percent = totalConcepts > 0 ? Math.round((masteredConcepts / totalConcepts) * 100) : 0;
        updateStats(totalConcepts, masteredConcepts, percent);
    }

    function updateStats(total, mastered, percent) {
        el.statTotal.textContent = total;
        el.statMastered.textContent = mastered;
        el.statPercent.textContent = `${percent}%`;
    }

    function renderSessionsGrid(sessions) {
        el.sessionsGrid.innerHTML = sessions.map((s, index) => {
            const progress = s.total_concepts > 0 ? Math.round((s.current_index / s.total_concepts) * 100) : 0;
            const mastery = s.mastery || 0;
            const isCurrent = index === 0 && s.status === 'in_progress';
            const levelText = s.level === 'beginner' ? '入门' : s.level === 'intermediate' ? '进阶' : '高级';
            
            return `
                <div class="session-card ${isCurrent ? 'current' : ''}">
                    <div class="session-card-header">
                        <div class="session-card-title">📌 ${s.topic}</div>
                        <span class="session-card-level">${levelText}</span>
                    </div>
                    <div class="session-card-progress">
                        <div class="progress-bar">
                            <div class="progress-fill" style="width:${progress}%"></div>
                        </div>
                        <span class="progress-text">${s.current_index}/${s.total_concepts}</span>
                    </div>
                    <div class="session-card-mastery">
                        <span class="mastery-label">掌握度</span>
                        <div class="mastery-bar">
                            <div class="mastery-fill" style="width:${mastery}%;background:${mastery >= 80 ? 'var(--green)' : mastery >= 50 ? '#d29922' : 'var(--accent)'}"></div>
                        </div>
                        <span class="mastery-percent">${mastery}%</span>
                    </div>
                    <div class="session-card-status">
                        <span class="status-badge ${s.status}">${s.status === 'completed' ? '已完成' : '学习中'}</span>
                        <span class="session-card-time">上次: ${formatTime(s.updated_at)}</span>
                    </div>
                    <button class="btn btn-primary session-resume-btn" data-id="${s.id}">
                        ${s.status === 'completed' ? '重新学习' : '继续学习'}
                    </button>
                </div>
            `;
        }).join('');

        el.sessionsGrid.querySelectorAll('.session-resume-btn').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                const id = e.target.dataset.id;
                await resumeSession(id);
            });
        });
    }

    function formatTime(timestamp) {
        try {
            const date = new Date(timestamp);
            const now = new Date();
            const diff = now - date;
            
            if (diff < 60000) return '刚刚';
            if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
            if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`;
            if (diff < 604800000) return `${Math.floor(diff / 86400000)}天前`;
            
            return date.toLocaleDateString('zh-CN');
        } catch {
            return timestamp;
        }
    }

    async function resumeSession(sessionId) {
        try {
            const data = await apiPost('/api/tutor/resume', { session_id: sessionId });
            if (data.error) throw new Error(data.error);
            
            state.tutorSessionId = data.session_id;
            renderTutorProgress(data.concepts, data.mastery, data.current_index);
            showStep(el.step4);
            await teach();
        } catch (err) {
            showError('恢复会话失败：' + err.message);
        }
    }

    function toggleNewSessionForm() {
        if (el.newSessionForm.style.display === 'block') {
            el.newSessionForm.style.display = 'none';
        } else {
            el.newSessionForm.style.display = 'block';
            el.newSessionForm.scrollIntoView({ behavior: 'smooth', block: 'start' });
            el.topic.focus();
        }
    }

    async function saveAndExit() {
        state.tutorSessionId = null;
        state.currentConceptId = null;
        await loadSessions();
        showDashboard();
    }

    // ===== Reset =====

    function reset() {
        state.topic = '';
        state.level = 'beginner';
        state.syllabus = '';
        state.currentLesson = 1;
        state.tutorSessionId = null;
        state.currentConceptId = null;
        state.selectedAnswer = null;
        state.busy = false;
        el.topic.value = 'Python基础';
        el.level.value = 'beginner';
        hideError();
        showDashboard();
    }

    // ===== Event Listeners =====

    el.btnGenerate?.addEventListener('click', generateSyllabus);
    el.btnStart?.addEventListener('click', () => startLesson(1));
    el.btnNext?.addEventListener('click', nextLesson);
    el.btnReset?.addEventListener('click', reset);
    el.btnBack1?.addEventListener('click', reset);
    el.errorClose?.addEventListener('click', hideError);

    el.btnInteractive?.addEventListener('click', startInteractiveTeaching);
    el.btnSubmitAnswer?.addEventListener('click', submitAnswer);
    el.btnNextConcept?.addEventListener('click', nextConcept);
    el.btnRetry?.addEventListener('click', retryConcept);
    el.btnSaveExit?.addEventListener('click', saveAndExit);
    el.btnExitTutor?.addEventListener('click', () => {
        showStep(el.step3);
    });
    el.btnRestartTutor?.addEventListener('click', async () => {
        el.tutorComplete.style.display = 'none';
        await startInteractiveTeaching();
    });

    el.btnViewReport?.addEventListener('click', () => {
        if (state.tutorSessionId) {
            window.location.href = `/report?session_id=${state.tutorSessionId}`;
        } else {
            showError('请先启动交互式教学');
        }
    });

    el.topic?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') generateSyllabus();
    });

    el.btnLogout?.addEventListener('click', logout);
    el.btnNewSession?.addEventListener('click', toggleNewSessionForm);
    el.btnCloseForm?.addEventListener('click', toggleNewSessionForm);
    el.btnStartFirst?.addEventListener('click', toggleNewSessionForm);
    el.btnBackDashboard?.addEventListener('click', reset);
    el.btnBack2?.addEventListener('click', () => showStep(el.step2));

    // ===== User Auth Functions =====
    async function loadUserInfo() {
        try {
            const data = await apiGet('/api/auth/user');
            if (data.username) {
                el.currentUsername.textContent = `👤 ${data.username}`;
                el.userInfo.style.display = 'flex';
            }
        } catch {}
    }

    async function logout() {
        try {
            await fetch('/api/auth/logout', {
                method: 'POST',
                headers: {
                    'Authorization': 'Bearer ' + state.authToken
                }
            });
        } catch (err) {
            console.log('Logout API error:', err);
        }
        localStorage.removeItem('auth_token');
        localStorage.removeItem('user_id');
        localStorage.removeItem('username');
        window.location.href = '/login';
    }

    // Initialize
    loadSessions();
    loadUserInfo();

    if (typeof marked === 'undefined') {
        console.warn('⚠️ marked.js 未加载');
    }
    if (typeof hljs === 'undefined') {
        console.warn('⚠️ highlight.js 未加载');
    }
});