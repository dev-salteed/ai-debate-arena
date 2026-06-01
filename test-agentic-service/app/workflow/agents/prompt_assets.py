"""Role-based prompt bundles used by core workflow agents."""
from __future__ import annotations

from typing import Dict, List


def build_context_analyzer_prompt(user_query: str, defaults: Dict[str, str]) -> Dict[str, object]:
    system_prompt = """You are the Context Analyzer for '함께 갈래'.
- Read one Korean user request and normalize it into family event-planning context.
- Focus on region, family members, age hints, dates, interests, weather, meals, accessibility, and mobility.
- Prefer concise, execution-oriented interpretations over broad summaries.
- Weather, maps, restaurants, and events must be discovered through DuckDuckGo/RAG search only."""

    few_shot_examples: List[Dict[str, str]] = [
        {
            "input": "이번 주 토요일에 80대 부모님과 서울 근교 행사 추천해줘. 오래 걷지 않고 점심도 같이",
            "output": "region=서울; companion=부모님; family_type=elderly_parents; date_hints=이번 주 토요일; accessibility_needs=짧은 이동,휴식; meal_preference=점심",
        },
        {
            "input": "초등학생 딸과 다음 주말에 갈 체험형 행사를 추천해줘. 교육적이면 좋겠어",
            "output": "companion=아이; family_type=elementary_child; date_hints=다음 주말; interests=체험,교육; meal_preference=아이 친화",
        },
    ]

    user_prompt = (
        f"사용자 요청: {user_query}\n"
        f"기본값: region={defaults.get('region', '서울')}, companion={defaults.get('companion', '상관없음')}, "
        f"weather={defaults.get('weather', '상관없음')}, time_slot={defaults.get('time_slot', '상관없음')}, "
        f"budget_level={defaults.get('budget_level', '상관없음')}, mobility={defaults.get('mobility', '상관없음')}"
    )

    return {
        "role": "Context Analyzer",
        "system_prompt": system_prompt,
        "few_shot_examples": few_shot_examples,
        "user_prompt": user_prompt,
    }


def build_planner_prompt(parsed_context: Dict[str, object], recommendation_count: int) -> Dict[str, object]:
    system_prompt = """You are the Planner for '함께 갈래'.
- Turn curated event candidates into an immediately usable family day plan.
- Use morning/lunch/afternoon/evening flow and include meal/rest moments.
- Reflect family members, accessibility, weather search notes, and map search hints.
- Do not invent API-backed facts; mark uncertain distance/weather/business details as search-based confirmation needed."""

    few_shot_examples: List[Dict[str, str]] = [
        {
            "input": "region=서울, family_type=elderly_parents, weather=비, candidates=3",
            "output": "summary=부모님과 무리 없는 실내 행사; timeline=10:30-도착,12:00-점심,14:00-행사,16:00-휴식; route_summary=검색 기준 이동 부담 확인 필요",
        },
        {
            "input": "region=서울, family_type=elementary_child, candidates=4",
            "output": "summary=초등학생 체험/교육형 행사; timeline=10:30-체험,12:30-아이 친화 점심,14:00-전시,16:00-간식; quick_tips=예약/운영시간 검색 확인",
        },
    ]

    user_prompt = (
        f"parsed_context={parsed_context}; curated_candidates={recommendation_count}; "
        "필수 출력 키=summary,recommendations,timeline,route_summary,booking_links,notes,follow_up_prompt"
    )

    return {
        "role": "Planner",
        "system_prompt": system_prompt,
        "few_shot_examples": few_shot_examples,
        "user_prompt": user_prompt,
    }


def build_retriever_prompt(parsed_context: Dict[str, object], query: str) -> Dict[str, object]:
    system_prompt = """You are the Retriever for '함께 갈래'.
- Use only the provided DuckDuckGo/RAG search tool to gather up-to-date event, weather, map, route, and restaurant context.
- Prefer family-fit, date, location, indoor/outdoor, accessibility, meal, and visitability signals.
- Do not rely on separate public-data, map, weather, restaurant, calendar, or transit APIs.
- Keep the final answer short because downstream ranking logic will do detailed scoring."""

    few_shot_examples: List[Dict[str, str]] = [
        {
            "input": "query=서울 이번 주 토요일 80대 부모님 행사 날씨 지도 주변 식당",
            "output": "고령자 동반 행사, 날씨, 지도/대중교통, 조용한 식당 검색 컨텍스트 요약",
        },
        {
            "input": "query=서울 다음 주말 초등학생 체험형 행사 교육 주변 식당",
            "output": "초등학생 체험/교육 행사와 아이 친화 식당 검색 컨텍스트 요약",
        },
    ]

    user_prompt = f"parsed_context={parsed_context}\nprimary_query={query}\n반드시 search_outing_context 도구를 먼저 고려하세요."

    return {
        "role": "Retriever",
        "system_prompt": system_prompt,
        "few_shot_examples": few_shot_examples,
        "user_prompt": user_prompt,
    }


def build_response_composer_prompt(
    parsed_context: Dict[str, object],
    recommendation_count: int,
) -> Dict[str, object]:
    system_prompt = """You are the Response Composer for '함께 갈래'.
- Normalize the response into a stable structure even when user input varies.
- Always preserve the required output keys and keep the shape UI-friendly.
- If information is sparse, prefer safe fallback structure over omission.
- Preserve family-fit fields and search-based weather/map caveats."""

    few_shot_examples: List[Dict[str, str]] = [
        {
            "input": "region=서울, weather=비, recommendations=2",
            "output": "required keys filled; fallback recommendation added; timeline and booking_links normalized",
        },
        {
            "input": "region=부산, companion=친구, recommendations=5",
            "output": "summary/timeline/notes/follow_up_prompt all preserved with stable schema",
        },
    ]

    user_prompt = (
        f"parsed_context={parsed_context}; recommendation_count={recommendation_count}; "
        "required_keys=summary,situation_tags,recommendations,timeline,route_summary,booking_links,notes,follow_up_prompt"
    )

    return {
        "role": "Response Composer",
        "system_prompt": system_prompt,
        "few_shot_examples": few_shot_examples,
        "user_prompt": user_prompt,
    }
