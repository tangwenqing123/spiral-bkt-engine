"""
BKT (Bayesian Knowledge Tracing) Engine.

纯 Python 实现，无外部依赖。每个知识点维护一个"已掌握概率"(0→1)，
学生答对/答错后根据 BKT 模型更新掌握度。

参数说明：
    p_init:    初始掌握概率 (默认 0.3)
    p_transit: 从未掌握到掌握的转移概率 (默认 0.1)
    p_slip:    已掌握但答错的概率 (默认 0.05)
    p_guess:   未掌握但猜对的概率 (默认 0.1)
"""
from __future__ import annotations


class BKTTracker:
    """贝叶斯知识追踪器 — 逐知识点追踪掌握概率。"""

    def __init__(self, p_init: float = 0.3, p_transit: float = 0.1,
                 p_slip: float = 0.05, p_guess: float = 0.1):
        self.p_init = p_init
        self.p_transit = p_transit
        self.p_slip = p_slip
        self.p_guess = p_guess
        self._mastery: dict[str, float] = {}

    def init_concept(self, concept_id: str, params: dict | None = None) -> float:
        """
        初始化指定知识点的掌握概率。

        Args:
            concept_id: 知识点 ID
            params: 可选参数覆盖，支持 {"P_init": 0.5}

        Returns:
            初始掌握概率
        """
        p_init = self.p_init
        if params:
            p_init = params.get("P_init", p_init)
        self._mastery[concept_id] = p_init
        return p_init

    def update(self, concept_id: str, is_correct: bool, params: dict | None = None) -> float:
        """
        根据答题结果更新指定知识点的掌握度。

        Args:
            concept_id: 知识点 ID
            is_correct: 是否答对
            params: 可选参数覆盖（仅本次生效），支持
                {"P_init", "P_learn"(=p_transit), "P_slip", "P_guess"}

        Returns:
            更新后的掌握概率 (0~1)
        """
        p_init = self.p_init
        p_transit = self.p_transit
        p_slip = self.p_slip
        p_guess = self.p_guess
        if params:
            p_init = params.get("P_init", p_init)
            p_transit = params.get("P_learn", p_transit)
            p_slip = params.get("P_slip", p_slip)
            p_guess = params.get("P_guess", p_guess)

        p_prev = self._mastery.get(concept_id, p_init)

        if is_correct:
            # 答对：应用 Bayes 公式
            # P(L|correct) = P(L) * (1 - P_slip) / P(correct)
            p_obs = p_prev * (1 - p_slip) + (1 - p_prev) * p_guess
            if p_obs > 0:
                p_post = p_prev * (1 - p_slip) / p_obs
            else:
                p_post = p_prev
        else:
            # 答错：应用 Bayes 公式
            # P(L|incorrect) = P(L) * P_slip / P(incorrect)
            p_obs = p_prev * p_slip + (1 - p_prev) * (1 - p_guess)
            if p_obs > 0:
                p_post = p_prev * p_slip / p_obs
            else:
                p_post = p_prev

        # 学习转移：每次观测后都有可能从未掌握 → 掌握
        p_new = p_post + (1 - p_post) * p_transit

        # 确保在 [0, 1] 范围内
        p_new = max(0.0, min(1.0, p_new))
        self._mastery[concept_id] = p_new
        return p_new

    def get_mastery(self, concept_id: str) -> float:
        """
        获取指定知识点的当前掌握度。

        Args:
            concept_id: 知识点 ID

        Returns:
            掌握概率 (0~1)，未见过的知识点返回 p_init
        """
        return self._mastery.get(concept_id, self.p_init)

    def is_mastered(self, concept_id: str, threshold: float = 0.8) -> bool:
        """
        判断指定知识点是否已达标。

        Args:
            concept_id: 知识点 ID
            threshold: 掌握度阈值，默认 0.8

        Returns:
            True 表示已达标
        """
        return self.get_mastery(concept_id) >= threshold

    def reset(self) -> None:
        """重置所有知识点的 BKT 状态。"""
        self._mastery = {}

    def reset_session(self) -> None:
        """reset 的别名（兼容旧调用）。"""
        self.reset()

    def get_all_mastery(self) -> dict[str, float]:
        """获取所有知识点的掌握度字典。"""
        return dict(self._mastery)
