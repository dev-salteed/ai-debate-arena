"""Response composer for 함께 갈래."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Dict, List

from utils.logger import log_agent_input, log_agent_output, setup_logger
from workflow.agents.prompt_assets import build_response_composer_prompt
from workflow.agents.response_guard import extract_json_text, missing_required_keys, parse_json
from workflow.state import AgentType, TodayWhatState


_REQUIRED_KEYS = (
    "summary",
    "situation_tags",
    "recommendations",
    "timeline",
    "route_summary",
    "booking_links",
    "notes",
    "follow_up_prompt",
)


def _normalize_final_plan(payload: Dict[str, object], state: TodayWhatState) -> Dict[str, object]:
    plan = deepcopy(payload)
    parsed_context = dict(state.get("parsed_context", {}))
    recommendations = list(plan.get("recommendations", []) or [])
    companion_label = str(parsed_context.get("companion", "가족"))
    family_phrase = "가족 상황" if companion_label in {"가족", "상관없음"} else f"{companion_label} 동반 가족 상황"

    if len(recommendations) < 3:
        fallback_recommendations = list(state.get("curated_candidates", []) or [])[:5]
        if len(fallback_recommendations) < 3:
            region = str(parsed_context.get("region", "서울")) or "서울"
            companion = str(parsed_context.get("companion", "상관없음"))
            weather = str(parsed_context.get("weather", "상관없음"))
            fallback_recommendations.extend(
                [
                    {
                        "name": f"{region} 실내 가족 행사",
                        "category": "전시",
                        "area": region,
                        "why_fit": f"{family_phrase}에 맞는 실내 행사 대안입니다.",
                        "indoor_outdoor": "실내",
                        "estimated_cost": "1인 1~3만원",
                        "best_for": companion,
                        "fit_score": 66,
                        "family_fit": "가족 구성원을 기준으로 이동 부담과 실내성을 우선 고려한 fallback 후보입니다.",
                        "accessibility_notes": "휴식 공간과 엘리베이터 여부는 검색 기준으로 확인하세요.",
                        "meal_suggestion": f"{region} 주변 가족 친화 식당을 검색으로 확인하세요.",
                        "weather_notes": f"{region} 방문일 날씨를 검색으로 재확인하세요.",
                        "map_search_hint": f"{region} 실내 가족 행사 지도 대중교통 주변 식당 검색",
                        "caution_notes": ["운영시간과 예약 가능 여부는 검색 결과로 확인하세요."],
                        "source_url": "",
                        "reservation_url": "",
                    },
                    {
                        "name": f"{region} 체험형 행사",
                        "category": "체험",
                        "area": region,
                        "why_fit": f"{weather} 날씨에도 가족과 검토하기 좋은 체험형 후보입니다.",
                        "indoor_outdoor": "실내",
                        "estimated_cost": "1인 1~4만원",
                        "best_for": companion,
                        "fit_score": 64,
                        "family_fit": "체험성과 소요 시간을 함께 확인할 fallback 후보입니다.",
                        "accessibility_notes": "연령 제한, 대기 시간, 보호자 동반 조건을 검색 기준으로 확인하세요.",
                        "meal_suggestion": f"{region} 주변 아이/가족 친화 식당을 검색으로 확인하세요.",
                        "weather_notes": f"{region} 방문일 날씨를 검색으로 재확인하세요.",
                        "map_search_hint": f"{region} 체험형 행사 지도 대중교통 주변 식당 검색",
                        "caution_notes": ["예약과 체험 가능 연령을 확인하세요."],
                        "source_url": "",
                        "reservation_url": "",
                    },
                    {
                        "name": f"{region} 가족 식당/카페",
                        "category": "식당",
                        "area": region,
                        "why_fit": "식사와 휴식 시간을 확보하기 위한 fallback 대안입니다.",
                        "indoor_outdoor": "실내",
                        "estimated_cost": "1인 2~5만원",
                        "best_for": companion,
                        "fit_score": 62,
                        "family_fit": "하루 일정의 체력 부담을 줄이기 위한 식사/휴식 후보입니다.",
                        "accessibility_notes": "좌석, 대기, 소음, 화장실 위치를 검색 기준으로 확인하세요.",
                        "meal_suggestion": f"{region} 주변 가족 친화 식당을 검색으로 확인하세요.",
                        "weather_notes": f"{region} 방문일 날씨를 검색으로 재확인하세요.",
                        "map_search_hint": f"{region} 가족 식당 카페 지도 검색",
                        "caution_notes": ["영업시간과 대기 가능성을 확인하세요."],
                        "source_url": "",
                        "reservation_url": "",
                    },
                ]
            )
        recommendations = fallback_recommendations[:5]
        plan["recommendations"] = recommendations

    if not plan.get("timeline"):
        time_slot = str(parsed_context.get("time_slot", "상관없음"))
        plan["timeline"] = [
            {
                "time": "13:00" if time_slot == "상관없음" else "10:00",
                "title": str(recommendations[0].get("name", "첫 번째 코스")),
                "detail": str(recommendations[0].get("why_fit", "")),
                "category": str(recommendations[0].get("category", "")),
                "place": str(recommendations[0].get("area", "")),
            },
            {
                "time": "15:00",
                "title": str(recommendations[1].get("name", "두 번째 코스")),
                "detail": str(recommendations[1].get("why_fit", "")),
                "category": str(recommendations[1].get("category", "")),
                "place": str(recommendations[1].get("area", "")),
            },
            {
                "time": "18:00",
                "title": str(recommendations[2].get("name", "세 번째 코스")),
                "detail": str(recommendations[2].get("why_fit", "")),
                "category": str(recommendations[2].get("category", "")),
                "place": str(recommendations[2].get("area", "")),
            },
        ]

    if not plan.get("booking_links"):
        links: List[Dict[str, str]] = []
        for recommendation in recommendations:
            url = str(recommendation.get("reservation_url") or recommendation.get("source_url") or "")
            if not url.startswith(("http://", "https://")):
                continue
            links.append(
                {
                    "name": str(recommendation.get("name", "")),
                    "url": url,
                    "type": "reservation" if recommendation.get("reservation_url") else "source",
                }
            )
        plan["booking_links"] = links[:5]

    missing = missing_required_keys(plan, _REQUIRED_KEYS)
    for key in missing:
        if key == "summary":
            plan[key] = "함께 갈래 가족 행사 추천을 준비했어요."
        elif key == "situation_tags":
            plan[key] = []
        elif key == "recommendations":
            plan[key] = []
        elif key == "timeline":
            plan[key] = []
        elif key == "route_summary":
            plan[key] = "추천된 후보를 같은 권역으로 묶었습니다. 실제 이동시간은 지도 검색 기준으로 확인하세요."
        elif key == "booking_links":
            plan[key] = []
        elif key == "notes":
            plan[key] = []
        elif key == "follow_up_prompt":
            plan[key] = "가족 구성원, 날짜, 지역을 바꾸면 다시 추천할게요."

    for recommendation in plan.get("recommendations", []):
        if not isinstance(recommendation, dict):
            continue
        recommendation.setdefault("fit_score", 60)
        recommendation.setdefault("family_fit", "가족 구성원 기준 적합도를 검색 결과와 함께 확인할 후보입니다.")
        recommendation.setdefault("accessibility_notes", "이동 부담과 휴식 공간은 검색 기준으로 확인하세요.")
        recommendation.setdefault("meal_suggestion", "주변 가족 친화 식당/카페를 DuckDuckGo/RAG 검색으로 확인하세요.")
        recommendation.setdefault("weather_notes", "방문일 날씨는 검색 결과 기준으로 재확인하세요.")
        recommendation.setdefault("map_search_hint", "지도, 대중교통, 주차, 주변 식당을 DuckDuckGo/RAG 검색으로 확인하세요.")
        recommendation.setdefault("caution_notes", ["운영시간과 예약 가능 여부는 방문 전 검색으로 확인하세요."])

    if len(plan.get("recommendations", [])) > 5:
        plan["recommendations"] = plan["recommendations"][:5]

    return plan


class ResponseComposerAgent:
    """최종 상태를 UI/API가 바로 쓰기 좋은 형태로 다듬는다."""

    def __init__(self, enable_rag: bool = True):
        self.role = AgentType.RESPONSE_COMPOSER
        self.enable_rag = enable_rag
        self.logger = setup_logger(f"{__name__}.{self.__class__.__name__}")

    def run(self, state: TodayWhatState) -> TodayWhatState:
        log_agent_input(self.logger, self.role, state)

        new_state = deepcopy(state)
        final_plan = new_state.get("final_plan", {})

        if isinstance(final_plan, str):
            try:
                parsed = parse_json(extract_json_text(final_plan))[0] if final_plan.strip() else {}
            except Exception:
                try:
                    parsed = json.loads(extract_json_text(final_plan))
                except Exception:
                    parsed = {}
            final_plan = parsed if isinstance(parsed, dict) else {}

        if not isinstance(final_plan, dict):
            final_plan = {}

        prompt_bundle = build_response_composer_prompt(
            parsed_context=dict(new_state.get("parsed_context", {})),
            recommendation_count=len(list(final_plan.get("recommendations", []) or [])),
        )
        final_plan = _normalize_final_plan(final_plan, new_state)
        final_plan["prompt_strategy"] = {
            "role": str(prompt_bundle["role"]),
            "few_shot_count": len(prompt_bundle["few_shot_examples"]),
            "required_keys": list(_REQUIRED_KEYS),
            "applied": True,
            "external_api_policy": "DuckDuckGo/RAG only",
        }
        new_state["final_plan"] = final_plan
        new_state["current_step"] = self.role
        new_state["completed"] = True

        messages = list(new_state.get("messages", []))
        messages.append(
            {
                "role": self.role,
                "content": (
                    "최종 응답 포맷 정리 완료 "
                    f"| role_prompt={prompt_bundle['role']} few_shot={len(prompt_bundle['few_shot_examples'])}"
                ),
            }
        )
        new_state["messages"] = messages[-20:]
        decision_memory = list(new_state.get("decision_memory", []))
        decision_memory.append(
            "RESPONSE_COMPOSER_PROMPT: "
            f"role={prompt_bundle['role']}, few_shot={len(prompt_bundle['few_shot_examples'])}"
        )
        new_state["decision_memory"] = decision_memory[-12:]

        log_agent_output(self.logger, self.role, final_plan)
        return new_state
