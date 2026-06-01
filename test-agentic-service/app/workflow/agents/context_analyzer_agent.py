"""Context analyzer for 함께 갈래."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Dict, List

from utils.logger import log_agent_input, log_agent_output, setup_logger
from workflow.agents.prompt_assets import build_context_analyzer_prompt
from workflow.state import AgentType, TodayWhatState

_REGION_KEYWORDS = (
    "서울",
    "부산",
    "인천",
    "대구",
    "대전",
    "광주",
    "울산",
    "수원",
    "제주",
    "성수",
    "홍대",
    "연남",
    "합정",
    "종로",
    "강남",
    "잠실",
    "이태원",
    "한남",
    "여의도",
    "해운대",
    "서면",
    "서울 근교",
    "경기",
    "고양",
    "과천",
    "용인",
    "파주",
)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _pick_region(query: str, fallback: str) -> str:
    normalized = _normalize_text(query)
    if "서울 근교" in normalized:
        return "서울 근교"
    for keyword in _REGION_KEYWORDS:
        if keyword in normalized:
            return keyword
    return fallback or "서울"


def _pick_companion(query: str, fallback: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("3대", "삼대", "할머니", "할아버지")):
        return "3대 가족"
    if any(token in normalized for token in ("80대", "70대", "부모님", "어머니", "아버지", "엄마", "아빠", "고령")):
        return "부모님"
    if any(token in normalized for token in ("초등", "아이", "자녀", "딸", "아들", "유아", "어린이")):
        return "아이"
    if any(token in normalized for token in ("썸", "연애", "연인", "커플", "데이트")):
        return "썸"
    if any(token in normalized for token in ("친구", "동행", "약속", "모임")):
        return "친구"
    if any(token in normalized for token in ("혼자", "솔로", "나혼자", "나 혼자")):
        return "혼자"
    if any(token in normalized for token in ("가족", "부모", "아이", "아이랑")):
        return "가족"
    return fallback or "상관없음"


def _pick_weather(query: str, fallback: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("비", "우천", "장마", "rain")):
        return "비"
    if any(token in normalized for token in ("눈", "snow", "폭설")):
        return "눈"
    if any(token in normalized for token in ("흐림", "구름", "쌀쌀")):
        return "흐림"
    if any(token in normalized for token in ("맑", "화창", "쾌청")):
        return "맑음"
    return fallback or "상관없음"


def _pick_time_slot(query: str, fallback: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("아침", "오전", "브런치", "아점")):
        return "오전"
    if any(token in normalized for token in ("점심", "오후", "낮", "점심쯤")):
        return "오후"
    if any(token in normalized for token in ("저녁", "밤", "야간", "퇴근")):
        return "저녁"
    if any(token in normalized for token in ("하루", "종일", "풀코스", "오픈런")):
        return "하루 종일"
    return fallback or "상관없음"


def _pick_budget_level(query: str, fallback: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("가성비", "저렴", "가볍게", "무료", "부담없", "싼")):
        return "가볍게"
    if any(token in normalized for token in ("프리미엄", "고급", "특별", "비싸", "여유")):
        return "여유"
    return fallback or "상관없음"


def _pick_mobility(query: str, fallback: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("오래 걷지", "짧은 이동", "무리 없이", "이동 편의", "가까운")):
        return "도보 위주"
    if any(token in normalized for token in ("도보", "걷", "산책")):
        return "도보 위주"
    if any(token in normalized for token in ("택시", "차로", "편하게")):
        return "택시 가능"
    if any(token in normalized for token in ("지하철", "버스", "대중교통")):
        return "대중교통"
    return fallback or "상관없음"


def _extract_keywords(query: str) -> List[str]:
    normalized = _normalize_text(query)
    candidates = [
        "데이트",
        "썸",
        "혼자",
        "친구",
        "가족",
        "전시",
        "카페",
        "체험",
        "원데이",
        "산책",
        "공연",
        "맛집",
        "실내",
        "예약",
        "행사",
        "축제",
        "박물관",
        "미술관",
        "교육",
        "가족",
    ]
    return [keyword for keyword in candidates if keyword in normalized]


def _pick_family_type(query: str, companion: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("80대", "70대", "고령", "부모님", "어머니", "아버지")):
        return "elderly_parents"
    if any(token in normalized for token in ("초등", "초등학생")):
        return "elementary_child"
    if any(token in normalized for token in ("유아", "미취학", "아기")):
        return "young_child"
    if companion == "3대 가족" or any(token in normalized for token in ("3대", "삼대")):
        return "three_generation"
    if companion in {"가족", "아이"}:
        return "family_with_children"
    return "general_family"


def _extract_age_group_hints(query: str) -> List[str]:
    normalized = _normalize_text(query)
    hints = []
    mapping = {
        "80대": ("80대", "팔순"),
        "70대": ("70대", "칠순"),
        "고령자": ("고령", "부모님", "어르신"),
        "초등학생": ("초등", "초등학생"),
        "유아": ("유아", "미취학", "아기"),
        "청소년": ("청소년", "중학생", "고등학생"),
    }
    for label, tokens in mapping.items():
        if any(token in normalized for token in tokens):
            hints.append(label)
    return hints


def _extract_date_hints(query: str) -> List[str]:
    normalized = _normalize_text(query)
    candidates = [
        "오늘",
        "내일",
        "이번 주말",
        "다음 주말",
        "이번 주 토요일",
        "이번 토요일",
        "토요일",
        "일요일",
        "6월",
        "연휴",
    ]
    return [keyword for keyword in candidates if keyword in normalized]


def _extract_interest_hints(query: str) -> List[str]:
    normalized = _normalize_text(query)
    candidates = ["행사", "축제", "전시", "공연", "체험", "교육", "박물관", "미술관", "과학관", "실내", "야외"]
    return [keyword for keyword in candidates if keyword in normalized]


def _pick_meal_preference(query: str, family_type: str) -> str:
    normalized = _normalize_text(query)
    if any(token in normalized for token in ("점심", "런치", "식사")):
        if family_type == "elderly_parents":
            return "부모님과 가기 좋은 조용한 점심 식당"
        if family_type in {"elementary_child", "young_child", "family_with_children"}:
            return "아이 친화 점심 식당"
        return "점심 식당"
    if any(token in normalized for token in ("카페", "간식", "디저트")):
        return "휴식 가능한 카페"
    if family_type == "elderly_parents":
        return "조용한 한식당"
    if family_type in {"elementary_child", "young_child", "family_with_children"}:
        return "아이 친화 식당"
    return "가족 친화 식당"


def _extract_accessibility_needs(query: str, family_type: str, mobility: str) -> List[str]:
    normalized = _normalize_text(query)
    needs = []
    if family_type == "elderly_parents":
        needs.extend(["짧은 이동", "휴식 공간", "계단/경사 확인", "소음 적은 동선"])
    if family_type in {"elementary_child", "young_child"}:
        needs.extend(["안전한 동선", "체험 시간 과밀 여부 확인"])
    if mobility == "도보 위주" or any(token in normalized for token in ("오래 걷지", "무리 없이", "이동 편의")):
        needs.append("도보 부담 최소화")
    return list(dict.fromkeys(needs))


class ContextAnalyzerAgent:
    """자연어 입력을 상황 중심 추천 컨텍스트로 정리한다."""

    def __init__(self, enable_rag: bool = True):
        self.role = AgentType.CONTEXT_ANALYZER
        self.enable_rag = enable_rag
        self.logger = setup_logger(f"{__name__}.{self.__class__.__name__}")

    def run(self, state: TodayWhatState) -> TodayWhatState:
        log_agent_input(self.logger, self.role, state)

        new_state = deepcopy(state)
        messages = list(new_state.get("messages", []))
        decision_memory = list(new_state.get("decision_memory", []))

        user_query = _normalize_text(new_state.get("user_query", ""))
        prompt_bundle = build_context_analyzer_prompt(
            user_query=user_query,
            defaults={
                "region": str(new_state.get("region", "서울")),
                "companion": str(new_state.get("companion", "상관없음")),
                "weather": str(new_state.get("weather", "상관없음")),
                "time_slot": str(new_state.get("time_slot", "상관없음")),
                "budget_level": str(new_state.get("budget_level", "상관없음")),
                "mobility": str(new_state.get("mobility", "상관없음")),
            },
        )
        region = _pick_region(user_query, new_state.get("region", "서울"))
        companion = _pick_companion(user_query, new_state.get("companion", "상관없음"))
        weather = _pick_weather(user_query, new_state.get("weather", "상관없음"))
        time_slot = _pick_time_slot(user_query, new_state.get("time_slot", "상관없음"))
        budget_level = _pick_budget_level(user_query, new_state.get("budget_level", "상관없음"))
        mobility = _pick_mobility(user_query, new_state.get("mobility", "상관없음"))
        keywords = _extract_keywords(user_query)
        family_type = _pick_family_type(user_query, companion)
        age_group_hints = _extract_age_group_hints(user_query)
        date_hints = _extract_date_hints(user_query)
        interest_hints = _extract_interest_hints(user_query)
        meal_preference = _pick_meal_preference(user_query, family_type)
        accessibility_needs = _extract_accessibility_needs(user_query, family_type, mobility)

        parsed = dict(new_state.get("parsed_context", {}))
        parsed.update(
            {
                "intent": user_query,
                "region": region,
                "companion": companion,
                "weather": weather,
                "time_slot": time_slot,
                "budget_level": budget_level,
                "mobility": mobility,
                "keywords": keywords,
                "category_hints": (interest_hints or keywords or ["행사", "전시", "체험"])[:5],
                "family_type": family_type,
                "age_group_hints": age_group_hints,
                "date_hints": date_hints,
                "interest_hints": interest_hints,
                "meal_preference": meal_preference,
                "accessibility_needs": accessibility_needs,
                "search_focus": " / ".join(
                    [value for value in [region, companion, family_type, weather, time_slot, budget_level] if value and value != "상관없음"]
                ),
                "must_have": ["행사 3~5개 추천", "가족 적합도", "식당/카페 제안", "weather_notes", "map_search_hint", "timeline"],
                "prefer_indoor": weather in {"비", "눈", "흐림"},
                "prompt_strategy": {
                    "role": str(prompt_bundle["role"]),
                    "few_shot_count": len(prompt_bundle["few_shot_examples"]),
                    "applied": True,
                },
            }
        )

        new_state["region"] = region
        new_state["companion"] = companion
        new_state["weather"] = weather
        new_state["time_slot"] = time_slot
        new_state["budget_level"] = budget_level
        new_state["mobility"] = mobility
        new_state["parsed_context"] = parsed
        new_state["current_step"] = self.role
        new_state["completed"] = False

        messages.append(
            {
                "role": self.role,
                "content": (
                    f"상황 분석 완료: 지역={region}, 동행={companion}, 날씨={weather}, "
                    f"시간대={time_slot}, 예산={budget_level}, 이동={mobility}, 가족유형={family_type} | "
                    f"role_prompt={prompt_bundle['role']} few_shot={len(prompt_bundle['few_shot_examples'])}"
                ),
            }
        )
        new_state["messages"] = messages[-20:]

        decision_memory.append(
            "CONTEXT_ANALYZER: "
            f"region={region}, companion={companion}, family_type={family_type}, weather={weather}, time_slot={time_slot}"
        )
        decision_memory.append(
            "CONTEXT_ANALYZER_PROMPT: "
            f"role={prompt_bundle['role']}, few_shot={len(prompt_bundle['few_shot_examples'])}"
        )
        new_state["decision_memory"] = decision_memory[-12:]

        log_agent_output(self.logger, self.role, parsed)
        return new_state
