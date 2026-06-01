"""Planner for 함께 갈래."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import re
from typing import Dict, List

from utils.logger import log_agent_input, log_agent_output, setup_logger
from workflow.agents.prompt_assets import build_planner_prompt
from workflow.state import AgentType, TodayWhatState


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _time_anchor(time_slot: str) -> str:
    mapping = {
        "오전": "10:00",
        "오후": "14:00",
        "저녁": "18:30",
        "하루 종일": "11:00",
        "상관없음": "13:00",
    }
    return mapping.get(time_slot, "13:00")


def _meal_title(parsed_context: Dict[str, object]) -> str:
    return _normalize_text(str(parsed_context.get("meal_preference", "가족 친화 식당"))) or "가족 친화 식당"


def _timeline_steps(recommendations: List[Dict[str, object]], time_slot: str) -> List[Dict[str, str]]:
    return _timeline_steps_with_context(recommendations, {"time_slot": time_slot})


def _timeline_steps_with_context(recommendations: List[Dict[str, object]], parsed_context: Dict[str, object]) -> List[Dict[str, str]]:
    time_slot = _normalize_text(str(parsed_context.get("time_slot", "상관없음")))
    start = _time_anchor(time_slot)
    meal_title = _meal_title(parsed_context)
    if time_slot == "오전":
        slots = [("10:00", "행사 도착"), ("12:00", meal_title), ("14:30", "오후 행사/휴식")]
    elif time_slot == "오후":
        slots = [("13:30", "행사 관람"), ("15:30", "카페/휴식"), ("18:00", meal_title)]
    elif time_slot == "저녁":
        slots = [("17:30", meal_title), ("19:00", "저녁 행사"), ("20:30", "귀가 전 휴식")]
    elif time_slot == "하루 종일":
        slots = [("10:30", "오전 행사"), ("12:30", meal_title), ("14:30", "오후 행사"), ("16:30", "카페/휴식"), ("18:00", "귀가")]
    else:
        slots = [("10:30", "오전 행사"), ("12:30", meal_title), ("14:30", "오후 행사"), ("16:30", "카페/휴식")]

    steps: List[Dict[str, str]] = []
    for index, slot_info in enumerate(slots):
        slot, default_title = slot_info
        recommendation = recommendations[index % len(recommendations)] if recommendations else {}
        if index in {1, 3} and ("식당" in default_title or "카페" in default_title or "휴식" in default_title):
            title = default_title
            detail = str(recommendation.get("meal_suggestion", f"{default_title}은 주변 검색 결과 기준으로 확인합니다."))
            category = "식사/휴식"
            place = str(recommendation.get("area", ""))
        else:
            title = str(recommendation.get("name", default_title))
            detail = str(recommendation.get("why_fit", "가족 구성원에 맞춰 무리 없는 일정으로 배치합니다."))
            category = str(recommendation.get("category", "행사"))
            place = str(recommendation.get("area", ""))
        steps.append(
            {
                "time": slot,
                "title": title,
                "detail": detail,
                "category": category,
                "place": place,
                "duration": "검색 기준 운영시간/이동시간 확인 필요",
            }
        )

    if len(steps) < 3:
        missing = 3 - len(steps)
        for offset in range(missing):
            steps.append(
                {
                    "time": f"{14 + offset}:00",
                    "title": "휴식 시간",
                    "detail": "가족 구성원의 체력에 맞춰 카페나 실내 휴식 공간을 검색 기준으로 확인합니다.",
                    "category": "휴식",
                    "place": "",
                }
            )

    return steps


def _route_summary(recommendations: List[Dict[str, object]], region: str) -> str:
    areas = [str(rec.get("area", "")).strip() for rec in recommendations if rec.get("area")]
    unique_areas = [area for idx, area in enumerate(areas) if area and area not in areas[:idx]]
    if len(unique_areas) <= 1:
        focus = unique_areas[0] if unique_areas else region
        return f"{focus} 한 권역 안에서 이동 부담이 적게 이어지도록 묶었습니다. 실제 거리와 교통편은 지도 검색 기준으로 방문 전 확인하세요."
    return f"{region} 기준으로 {unique_areas[0]}에서 시작해 {unique_areas[-1]} 쪽으로 이어지는 동선입니다. 실제 이동시간은 지도/대중교통 검색으로 확인하세요."


def _booking_links(recommendations: List[Dict[str, object]]) -> List[Dict[str, str]]:
    links: List[Dict[str, str]] = []
    seen = set()
    for recommendation in recommendations:
        for url_key, link_type in (("reservation_url", "reservation"), ("source_url", "source")):
            url = _normalize_text(str(recommendation.get(url_key, "")))
            if not url or not url.startswith(("http://", "https://")):
                continue
            if url in seen:
                continue
            links.append(
                {
                    "name": str(recommendation.get("name", "")),
                    "url": url,
                    "type": link_type,
                }
            )
            seen.add(url)
            break
    return links[:5]


def _context_note(parsed_context: Dict[str, object]) -> str:
    search_context = str(parsed_context.get("search_context", "") or "")
    if not search_context:
        return ""
    lines = [line.strip() for line in search_context.splitlines() if line.strip()]
    for line in lines:
        if line.startswith("[") or line.startswith("출처:") or "===" in line:
            continue
        return f"검색 컨텍스트 반영: {line[:110].rstrip()}"
    return ""


def _fallback_plan(parsed_context: Dict[str, object]) -> Dict[str, object]:
    region = _normalize_text(str(parsed_context.get("region", "서울"))) or "서울"
    companion = _normalize_text(str(parsed_context.get("companion", "상관없음")))
    weather = _normalize_text(str(parsed_context.get("weather", "상관없음")))
    time_slot = _normalize_text(str(parsed_context.get("time_slot", "상관없음")))
    budget_level = _normalize_text(str(parsed_context.get("budget_level", "상관없음")))

    recommendations = [
        {
            "name": f"{region} 실내 전시/박물관 가족 행사",
            "category": "전시",
            "area": region,
            "why_fit": f"{companion} 가족 상황에 맞춰 날씨 영향을 줄이기 좋은 기본 후보입니다.",
            "indoor_outdoor": "실내",
            "estimated_cost": "1인 1~3만원",
            "best_for": companion,
            "fit_score": 68,
            "family_fit": "검색 결과가 부족할 때 쓰는 실내 가족 행사 대안입니다.",
            "accessibility_notes": "엘리베이터, 휴식 공간, 화장실 위치는 검색 기준으로 확인하세요.",
            "meal_suggestion": f"{region} 주변 가족 친화 식당을 검색으로 확인하세요.",
            "weather_notes": f"{region} 방문일 날씨는 검색으로 다시 확인하세요.",
            "map_search_hint": f"{region} 실내 전시 지도 대중교통 주변 식당 검색",
            "caution_notes": ["운영시간과 예약 가능 여부는 방문 전 검색 결과로 확인하세요."],
            "source_url": "",
            "reservation_url": "",
        },
        {
            "name": f"{region} 체험형 행사",
            "category": "체험",
            "area": region,
            "why_fit": f"{weather} 날씨에도 일정 조정이 쉽고 가족이 함께 참여하기 좋습니다.",
            "indoor_outdoor": "실내",
            "estimated_cost": "1인 1~4만원",
            "best_for": companion,
            "fit_score": 66,
            "family_fit": "어린이/가족 동반 기준으로 체험성과 소요 시간을 함께 확인할 후보입니다.",
            "accessibility_notes": "대기 시간과 체험 연령 제한을 검색 기준으로 확인하세요.",
            "meal_suggestion": f"{region} 주변 가족 친화 식당을 검색으로 확인하세요.",
            "weather_notes": f"{region} 방문일 날씨는 검색으로 다시 확인하세요.",
            "map_search_hint": f"{region} 체험형 행사 지도 대중교통 주변 식당 검색",
            "caution_notes": ["예약, 연령 제한, 보호자 동반 여부를 확인하세요."],
            "source_url": "",
            "reservation_url": "",
        },
        {
            "name": f"{region} 가족 친화 식당/카페",
            "category": "식당",
            "area": region,
            "why_fit": f"{time_slot} 흐름에 맞춰 식사와 휴식을 넣어 가족 체력 부담을 줄입니다.",
            "indoor_outdoor": "실내",
            "estimated_cost": "1인 2~5만원",
            "best_for": companion,
            "fit_score": 64,
            "family_fit": "식사와 휴식을 포함해 하루 일정을 안정적으로 만드는 보조 후보입니다.",
            "accessibility_notes": "대기, 좌석, 소음, 화장실 위치는 검색 기준으로 확인하세요.",
            "meal_suggestion": f"{region} 주변 가족 친화 식당을 검색으로 확인하세요.",
            "weather_notes": f"{region} 방문일 날씨는 검색으로 다시 확인하세요.",
            "map_search_hint": f"{region} 가족 식당 카페 지도 검색",
            "caution_notes": ["영업시간과 대기 가능성을 방문 전 확인하세요."],
            "source_url": "",
            "reservation_url": "",
        },
    ]

    return {
        "summary": f"{region} 중심으로 가족과 바로 검토하기 쉬운 기본 행사 대안을 준비했어요.",
        "situation_tags": [tag for tag in [region, companion, weather, time_slot, budget_level] if tag and tag != "상관없음"],
        "recommendations": recommendations,
        "timeline": _timeline_steps_with_context(recommendations, parsed_context),
        "route_summary": f"{region}에서 무리 없이 즐길 수 있는 기본 동선입니다. 실제 이동시간은 지도 검색 기준으로 확인하세요.",
        "booking_links": [],
        "notes": ["검색 결과가 부족해서 기본 대안으로 채웠습니다."],
        "follow_up_prompt": "가족 구성원, 날짜, 이동 조건을 바꾸면 더 정확하게 다시 짜드릴게요.",
        "fallback_option": "실내 전시/박물관 + 가족 식당 + 카페 휴식 조합으로 재검색",
        "quick_tips": ["방문 전 운영시간과 예약 가능 여부를 검색으로 확인해 주세요.", "날씨와 실제 이동시간은 DuckDuckGo/RAG 검색 결과 기준으로 다시 확인해 주세요."],
    }


class PlannerAgent:
    """큐레이션된 추천을 시간대별 일정으로 묶는다."""

    def __init__(self, enable_rag: bool = True):
        self.role = AgentType.PLANNER
        self.enable_rag = enable_rag
        self.logger = setup_logger(f"{__name__}.{self.__class__.__name__}")

    def run(self, state: TodayWhatState) -> TodayWhatState:
        log_agent_input(self.logger, self.role, state)

        new_state = deepcopy(state)
        parsed_context = dict(new_state.get("parsed_context", {}))
        recommendations = list(new_state.get("curated_candidates", []) or [])
        prompt_bundle = build_planner_prompt(parsed_context, len(recommendations))

        if len(recommendations) < 3:
            final_plan = _fallback_plan(parsed_context)
        else:
            region = _normalize_text(str(parsed_context.get("region", "서울"))) or "서울"
            companion = _normalize_text(str(parsed_context.get("companion", "상관없음")))
            weather = _normalize_text(str(parsed_context.get("weather", "상관없음")))
            time_slot = _normalize_text(str(parsed_context.get("time_slot", "상관없음")))
            budget_level = _normalize_text(str(parsed_context.get("budget_level", "상관없음")))
            mobility = _normalize_text(str(parsed_context.get("mobility", "상관없음")))
            keywords = list(parsed_context.get("keywords", []) or [])

            if companion == "상관없음":
                summary = f"{region} 중심으로 가족과 검토 가능한 행사 추천 {min(5, len(recommendations))}개를 골랐어요."
            elif companion == "가족":
                summary = f"{region}에서 가족 상황에 맞는 행사 추천 {min(5, len(recommendations))}개를 골랐어요."
            else:
                summary = f"{region}에서 {companion} 동반 가족 상황에 맞는 행사 추천 {min(5, len(recommendations))}개를 골랐어요."
            if weather != "상관없음":
                summary += f" {weather} 날씨를 고려해 {('실내' if weather in {'비', '눈', '흐림'} else '혼합')} 위주로 정리했습니다."

            family_type = _normalize_text(str(parsed_context.get("family_type", "")))
            situation_tags = [tag for tag in [region, companion, family_type, weather, time_slot, budget_level, mobility] if tag and tag != "상관없음"]
            situation_tags.extend([keyword for keyword in keywords if keyword not in situation_tags])
            situation_tags.extend([str(tag) for tag in list(parsed_context.get("date_hints", []) or []) if str(tag) not in situation_tags])
            situation_tags = list(dict.fromkeys(situation_tags))[:8]

            final_plan = {
                "summary": summary,
                "situation_tags": situation_tags,
                "recommendations": recommendations[:5],
                "timeline": _timeline_steps_with_context(recommendations, parsed_context),
                "route_summary": _route_summary(recommendations, region),
                "booking_links": _booking_links(recommendations),
                "notes": [
                    f"{region} 기준으로 DuckDuckGo/RAG 검색 결과를 정리했습니다.",
                    "운영시간, 휴무일, 실제 거리, 날씨는 방문 전 검색 결과와 공식 페이지로 다시 확인해 주세요.",
                ],
                "follow_up_prompt": "원하면 가족 구성원, 날짜, 지역, 이동 조건을 바꿔서 다시 짜드릴게요.",
                "fallback_option": (
                    "검색이 더 필요하면 실내 전시/박물관 + 가족 식당 + 카페 휴식 조합으로 다시 좁혀볼 수 있어요."
                ),
                "quick_tips": [
                    "예약 링크가 있는 곳은 미리 확인하면 대기 시간을 줄일 수 있어요.",
                    "비가 오면 실내 행사와 가까운 식당을 먼저 확인하는 편이 안정적입니다.",
                    "지도, 날씨, 식당 정보는 별도 API 없이 검색 결과 기준으로만 안내합니다.",
                    f"현재 시간대는 {time_slot or '상관없음'} 기준으로 묶었습니다.",
                ],
            }
            context_note = _context_note(parsed_context)
            if context_note:
                final_plan["notes"].append(context_note)

        final_plan.setdefault("summary", "")
        final_plan.setdefault("situation_tags", [])
        final_plan.setdefault("recommendations", [])
        final_plan.setdefault("timeline", [])
        final_plan.setdefault("route_summary", "")
        final_plan.setdefault("booking_links", [])
        final_plan.setdefault("notes", [])
        final_plan.setdefault("follow_up_prompt", "원하시면 조건을 바꿔 다시 추천할게요.")
        final_plan.setdefault("fallback_option", "실내 카페 + 전시 + 체험 조합으로 재검색")
        final_plan.setdefault("quick_tips", [])

        if not final_plan["recommendations"]:
            final_plan["recommendations"] = _fallback_plan(parsed_context)["recommendations"]
            final_plan["timeline"] = _timeline_steps_with_context(final_plan["recommendations"], parsed_context)
            final_plan["booking_links"] = _booking_links(final_plan["recommendations"])

        new_state["final_plan"] = final_plan
        new_state["current_step"] = self.role

        messages = list(new_state.get("messages", []))
        messages.append(
            {
                "role": self.role,
                "content": (
                    "추천 일정과 응답 구조를 최종 정리했습니다. "
                    f"| role_prompt={prompt_bundle['role']} few_shot={len(prompt_bundle['few_shot_examples'])}"
                    + (" | search_context 반영" if parsed_context.get("search_context") else "")
                ),
            }
        )
        new_state["messages"] = messages[-20:]
        decision_memory = list(new_state.get("decision_memory", []))
        decision_memory.append(
            "PLANNER_PROMPT: "
            f"role={prompt_bundle['role']}, few_shot={len(prompt_bundle['few_shot_examples'])}"
        )
        new_state["decision_memory"] = decision_memory[-12:]
        new_state["completed"] = True

        log_agent_output(self.logger, self.role, final_plan)
        return new_state
