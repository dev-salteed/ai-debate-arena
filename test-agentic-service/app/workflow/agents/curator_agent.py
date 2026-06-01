"""Curator for 함께 갈래."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Dict, List, Sequence

from utils.logger import log_agent_input, log_agent_output, setup_logger
from workflow.state import AgentType, TodayWhatState

try:
    from retrieval.search_service import dedupe_results
except ModuleNotFoundError:  # pragma: no cover - import path fallback
    from app.retrieval.search_service import dedupe_results


_CATEGORY_ORDER = ("축제", "전시", "공연", "체험", "박물관", "식당", "카페", "복합")


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _infer_category(text: str) -> str:
    normalized = _normalize_text(text).lower()
    mapping = {
        "축제": ("축제", "페스티벌", "festival"),
        "전시": ("전시", "미술", "갤러리", "아트", "museum", "exhibition"),
        "공연": ("공연", "연극", "뮤지컬", "콘서트", "라이브"),
        "체험": ("체험", "공방", "클래스", "원데이", "만들기", "프로그램"),
        "박물관": ("박물관", "과학관", "기념관", "체험관"),
        "식당": ("맛집", "레스토랑", "식당", "한식", "다이닝"),
        "카페": ("카페", "커피", "브런치", "베이커리", "디저트"),
    }
    for category in _CATEGORY_ORDER:
        keywords = mapping.get(category, ())
        if any(keyword.lower() in normalized for keyword in keywords):
            return category
    return "복합"


def _infer_area(result: Dict[str, object], fallback_region: str) -> str:
    area = _normalize_text(str(result.get("area", "")))
    if area:
        return area
    text = " ".join(
        [
            str(result.get("title", "")),
            str(result.get("body", "")),
            str(result.get("href", "")),
        ]
    )
    for keyword in (
        "서울",
        "부산",
        "인천",
        "대구",
        "대전",
        "광주",
        "울산",
        "제주",
        "성수",
        "홍대",
        "연남",
        "종로",
        "강남",
        "잠실",
        "이태원",
        "한남",
        "여의도",
        "해운대",
    ):
        if keyword in text:
            return keyword
    return fallback_region or "국내"


def _infer_indoor_outdoor(category: str, weather: str) -> str:
    if category in {"전시", "카페", "체험", "공연", "식당", "박물관"}:
        return "실내"
    if category == "축제":
        return "실외"
    if weather in {"비", "눈", "흐림"}:
        return "실내"
    return "혼합"


def _estimate_cost(category: str, budget_level: str) -> str:
    if budget_level == "가볍게":
        return "1인 0~2만원"
    if budget_level == "여유":
        return "1인 3~7만원"
    if category in {"공연", "전시"}:
        return "1인 1~4만원"
    if category in {"체험", "박물관"}:
        return "1인 2~5만원"
    if category == "식당":
        return "1인 1.5~4만원"
    return "1인 1~3만원"


def _best_for(companion: str, weather: str, category: str) -> str:
    if companion == "부모님":
        base = "부모님과 무리 없이 다녀오기 좋은"
    elif companion == "아이":
        base = "아이와 체험하고 배우기 좋은"
    elif companion == "3대 가족":
        base = "세대별 만족도를 균형 있게 맞추기 좋은"
    elif companion == "썸":
        base = "분위기 있는"
    elif companion == "친구":
        base = "편하게 수다 떨기 좋은"
    elif companion == "혼자":
        base = "혼자 여유 있게 즐기기 좋은"
    elif companion == "가족":
        base = "가족과 함께하기 좋은"
    else:
        base = "상황에 맞는"

    if weather in {"비", "눈"}:
        base += " 실내"
    elif category == "축제":
        base += " 야외"
    return base


def _fit_score(parsed_context: Dict[str, object], category: str, indoor_outdoor: str, body: str) -> int:
    family_type = _normalize_text(str(parsed_context.get("family_type", "general_family")))
    score = 72
    haystack = _normalize_text(body)
    if family_type == "elderly_parents":
        if indoor_outdoor == "실내":
            score += 10
        if category in {"전시", "박물관", "공연", "식당", "카페"}:
            score += 8
        if any(token in haystack for token in ("휴식", "의자", "실내", "주차", "대중교통")):
            score += 5
        if category == "축제":
            score -= 8
    elif family_type in {"elementary_child", "young_child", "family_with_children"}:
        if category in {"체험", "박물관", "축제", "전시"}:
            score += 10
        if any(token in haystack for token in ("교육", "체험", "어린이", "가족", "안전")):
            score += 6
    elif family_type == "three_generation":
        if category in {"전시", "박물관", "체험", "복합"}:
            score += 8
    return max(45, min(96, score))


def _family_fit(parsed_context: Dict[str, object], category: str, indoor_outdoor: str) -> str:
    family_type = _normalize_text(str(parsed_context.get("family_type", "general_family")))
    if family_type == "elderly_parents":
        return f"고령자 동반 기준으로 {indoor_outdoor} 여부와 휴식/이동 부담을 우선 확인할 후보입니다."
    if family_type in {"elementary_child", "young_child", "family_with_children"}:
        return f"어린이 동반 기준으로 {category}의 체험성, 교육성, 안전성을 우선 본 후보입니다."
    if family_type == "three_generation":
        return "3대 가족 기준으로 이동 부담과 세대별 흥미 균형을 함께 볼 후보입니다."
    return "가족 나들이 기준으로 일정과 식사를 함께 묶기 좋은 후보입니다."


def _accessibility_notes(parsed_context: Dict[str, object], indoor_outdoor: str) -> str:
    needs = list(parsed_context.get("accessibility_needs", []) or [])
    if needs:
        return f"접근성 조건({', '.join(str(need) for need in needs[:4])})을 검색 기준으로 확인하세요."
    if indoor_outdoor == "실외":
        return "야외 비중이 있어 날씨와 이동 동선을 검색 기준으로 확인하세요."
    return "실내 동선, 엘리베이터, 휴식 공간은 방문 전 검색 결과로 확인하세요."


def _meal_suggestion(parsed_context: Dict[str, object], area: str) -> str:
    meal = _normalize_text(str(parsed_context.get("meal_preference", "가족 친화 식당")))
    return f"{area} 주변 {meal}을 DuckDuckGo/RAG 검색 기준으로 함께 확인하세요."


def _weather_notes(parsed_context: Dict[str, object], indoor_outdoor: str) -> str:
    region = _normalize_text(str(parsed_context.get("region", "서울")))
    date_text = " ".join(list(parsed_context.get("date_hints", []) or [])) or "방문일"
    weather = _normalize_text(str(parsed_context.get("weather", "상관없음")))
    if weather in {"비", "눈", "흐림"} or indoor_outdoor == "실외":
        return f"{region} {date_text} 날씨를 검색으로 다시 확인하고, 우천 시 실내 대안을 우선하세요."
    return f"{region} {date_text} 날씨는 검색 결과 기준으로 방문 전 재확인하세요."


def _map_search_hint(name: str, area: str) -> str:
    target = name or area
    return f"{target} 지도, 대중교통, 주차, 주변 식당을 DuckDuckGo/RAG 검색으로 확인하세요."


def _caution_notes(parsed_context: Dict[str, object], category: str) -> List[str]:
    family_type = _normalize_text(str(parsed_context.get("family_type", "general_family")))
    notes = ["운영시간, 휴무, 예약 가능 여부는 검색 결과와 공식 페이지로 방문 전 확인하세요."]
    if family_type == "elderly_parents":
        notes.append("오래 서 있어야 하는 행사인지, 계단/경사와 휴식 공간이 있는지 확인하세요.")
    if family_type in {"elementary_child", "young_child", "family_with_children"}:
        notes.append("체험 연령 제한, 보호자 동반 조건, 혼잡 시간을 확인하세요.")
    if category == "축제":
        notes.append("야외 행사일 수 있어 우천, 그늘, 화장실, 휴식 동선을 확인하세요.")
    return notes


def _booking_url(result: Dict[str, object]) -> str:
    return _normalize_text(
        str(result.get("reservation_url") or result.get("href") or "")
    )


def _source_url(result: Dict[str, object]) -> str:
    return _normalize_text(str(result.get("href") or ""))


def _context_snippet(parsed_context: Dict[str, object], fallback_body: str) -> str:
    search_context = str(parsed_context.get("search_context", "") or "")
    if search_context:
        lines = [line.strip() for line in search_context.splitlines() if line.strip()]
        for line in lines:
            if line.startswith("[") or line.startswith("출처:") or "===" in line:
                continue
            return f"검색 결과 반영: {line[:80].rstrip()}"
    return fallback_body[:90].rstrip() if fallback_body else ""


def _make_recommendation(
    result: Dict[str, object],
    parsed_context: Dict[str, object],
    index: int,
) -> Dict[str, object]:
    title = _normalize_text(str(result.get("title", ""))) or f"추천 코스 {index + 1}"
    body = _normalize_text(str(result.get("body", "")))
    region = _normalize_text(str(parsed_context.get("region", "서울"))) or "서울"
    companion = _normalize_text(str(parsed_context.get("companion", "상관없음")))
    weather = _normalize_text(str(parsed_context.get("weather", "상관없음")))
    budget_level = _normalize_text(str(parsed_context.get("budget_level", "상관없음")))
    category = _normalize_text(str(result.get("category", ""))) or _infer_category(f"{title} {body}")
    area = _infer_area(result, fallback_region=region)
    indoor_outdoor = _infer_indoor_outdoor(category, weather)
    fit_score = _fit_score(parsed_context, category, indoor_outdoor, body)

    why_fit_bits = [
        f"{region}에서 가족과 찾아보기 좋은 {category} 후보",
        _best_for(companion, weather, category),
    ]
    context_snippet = _context_snippet(parsed_context, body)
    if context_snippet:
        why_fit_bits.append(context_snippet)

    return {
        "name": title,
        "category": category,
        "area": area,
        "why_fit": " / ".join(bit for bit in why_fit_bits if bit),
        "indoor_outdoor": indoor_outdoor,
        "estimated_cost": _estimate_cost(category, budget_level),
        "best_for": companion if companion != "상관없음" else "상관없음",
        "fit_score": fit_score,
        "family_fit": _family_fit(parsed_context, category, indoor_outdoor),
        "accessibility_notes": _accessibility_notes(parsed_context, indoor_outdoor),
        "meal_suggestion": _meal_suggestion(parsed_context, area),
        "weather_notes": _weather_notes(parsed_context, indoor_outdoor),
        "map_search_hint": _map_search_hint(title, area),
        "caution_notes": _caution_notes(parsed_context, category),
        "source_url": _source_url(result),
        "reservation_url": _booking_url(result),
        "query": _normalize_text(str(result.get("query", ""))),
        "score": float(result.get("score", 0.0) or 0.0),
    }


def _fallback_recommendations(parsed_context: Dict[str, object], needed: int) -> List[Dict[str, object]]:
    region = _normalize_text(str(parsed_context.get("region", "서울"))) or "서울"
    companion = _normalize_text(str(parsed_context.get("companion", "상관없음")))
    weather = _normalize_text(str(parsed_context.get("weather", "상관없음")))
    budget_level = _normalize_text(str(parsed_context.get("budget_level", "상관없음")))
    keywords = list(parsed_context.get("keywords", []) or [])
    interest_hints = list(parsed_context.get("interest_hints", []) or [])
    category_cycle = list(dict.fromkeys([*(interest_hints[:3] or keywords[:3] or []), "전시", "체험", "박물관", "축제"]))

    fallback: List[Dict[str, object]] = []
    for index in range(needed):
        category = category_cycle[index % len(category_cycle)] if category_cycle else "카페"
        recommendation = {
            "name": f"{region} {category} 가족 행사 후보 {index + 1}",
            "category": category if category in _CATEGORY_ORDER else "복합",
            "area": region,
            "why_fit": (
                f"검색 결과가 부족할 때를 대비한 {region} 중심의 가족 행사 대안입니다. "
                f"{companion} 상황과 {weather} 조건을 고려해 {category} 위주로 구성했습니다."
            ),
            "indoor_outdoor": "실내" if weather in {"비", "눈", "흐림"} or category in {"카페", "전시", "체험", "박물관"} else "혼합",
            "estimated_cost": _estimate_cost(category, budget_level),
            "best_for": companion if companion != "상관없음" else "상관없음",
            "fit_score": 68,
            "family_fit": _family_fit(parsed_context, category, "실내"),
            "accessibility_notes": _accessibility_notes(parsed_context, "실내"),
            "meal_suggestion": _meal_suggestion(parsed_context, region),
            "weather_notes": _weather_notes(parsed_context, "실내"),
            "map_search_hint": _map_search_hint(f"{region} {category}", region),
            "caution_notes": _caution_notes(parsed_context, category),
            "source_url": "",
            "reservation_url": "",
            "query": "",
            "score": 0.0,
        }
        fallback.append(recommendation)
    return fallback


class CuratorAgent:
    """검색 결과를 3~5개 가족 행사 추천 카드로 정리한다."""

    def __init__(self, enable_rag: bool = True):
        self.role = AgentType.CURATOR
        self.enable_rag = enable_rag
        self.logger = setup_logger(f"{__name__}.{self.__class__.__name__}")

    def run(self, state: TodayWhatState) -> TodayWhatState:
        log_agent_input(self.logger, self.role, state)

        new_state = deepcopy(state)
        parsed_context = dict(new_state.get("parsed_context", {}))
        raw_results = list(new_state.get("raw_search_results", []) or [])
        constraints_memory = dict(new_state.get("constraints_memory", {}))
        decision_memory = list(new_state.get("decision_memory", []))

        deduped_results = dedupe_results(raw_results)
        recommendations = [
            _make_recommendation(result, parsed_context, index)
            for index, result in enumerate(deduped_results[:5])
        ]

        if len(recommendations) < 3:
            recommendations.extend(
                _fallback_recommendations(parsed_context, 3 - len(recommendations))
            )

        recommendations = recommendations[:5]
        has_booking_link = any(bool(rec.get("reservation_url")) for rec in recommendations)

        new_state["curated_candidates"] = recommendations
        parsed_context["curated_count"] = len(recommendations)
        parsed_context["has_booking_link"] = has_booking_link
        parsed_context["search_context_applied_to_curation"] = bool(parsed_context.get("search_context"))
        new_state["parsed_context"] = parsed_context
        constraints_memory["candidate_count"] = str(len(recommendations))
        constraints_memory["has_booking_link"] = "true" if has_booking_link else "false"
        constraints_memory.setdefault("broaden_search", "false")
        new_state["constraints_memory"] = constraints_memory
        new_state["current_step"] = self.role

        messages = list(new_state.get("messages", []))
        messages.append(
            {
                "role": self.role,
                "content": (
                    f"추천 후보 {len(recommendations)}개 정리 완료"
                    + (" (예약 링크 포함)" if has_booking_link else "")
                    + (" | search_context 반영" if parsed_context.get("search_context") else "")
                ),
            }
        )
        new_state["messages"] = messages[-20:]

        decision_memory.append(
            "CURATOR: "
            f"candidates={len(recommendations)}, booking_link={has_booking_link}"
        )
        if parsed_context.get("search_context"):
            decision_memory.append("CURATOR_CONTEXT: search_context_applied=true")
        new_state["decision_memory"] = decision_memory[-12:]

        log_agent_output(self.logger, self.role, recommendations)
        return new_state
