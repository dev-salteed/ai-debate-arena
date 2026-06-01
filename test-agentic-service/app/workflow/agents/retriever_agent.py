"""Retriever for 함께 갈래."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Dict, List, Sequence

from utils.logger import log_agent_input, log_agent_output, setup_logger
from workflow.agents.prompt_assets import build_retriever_prompt
from workflow.agents.tool_runner import invoke_with_tool_calls
from workflow.state import AgentType, TodayWhatState

try:
    from retrieval.search_service import search_outing_candidates, search_outing_context_tool, search_with_context
except ModuleNotFoundError:  # pragma: no cover - import path fallback
    from app.retrieval.search_service import search_outing_candidates, search_outing_context_tool, search_with_context


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _category_terms(parsed_context: Dict[str, object]) -> List[str]:
    keywords = list(parsed_context.get("category_hints", []) or [])
    if not keywords:
        keywords = list(parsed_context.get("keywords", []) or [])
    if not keywords:
        keywords = ["행사", "전시", "체험"]
    return keywords[:5]


def _build_queries(parsed_context: Dict[str, object], broaden_search: bool) -> List[str]:
    region = _normalize_text(str(parsed_context.get("region", "서울"))) or "서울"
    companion = _normalize_text(str(parsed_context.get("companion", "상관없음")))
    weather = _normalize_text(str(parsed_context.get("weather", "상관없음")))
    time_slot = _normalize_text(str(parsed_context.get("time_slot", "상관없음")))
    budget_level = _normalize_text(str(parsed_context.get("budget_level", "상관없음")))
    mobility = _normalize_text(str(parsed_context.get("mobility", "상관없음")))
    keywords = _category_terms(parsed_context)
    intent = _normalize_text(str(parsed_context.get("intent", "")))
    family_type = _normalize_text(str(parsed_context.get("family_type", "general_family")))
    date_hints = " ".join(list(parsed_context.get("date_hints", []) or []))
    meal_preference = _normalize_text(str(parsed_context.get("meal_preference", "가족 친화 식당")))
    access_terms = " ".join(list(parsed_context.get("accessibility_needs", []) or []))

    keyword_block = " ".join(keywords[:3])
    queries = [
        f"{region} {date_hints} {companion} {keyword_block} 행사 축제 전시 체험 추천".strip(),
        f"{region} {date_hints} 날씨 {companion} 가족 나들이".strip(),
        f"{region} {keyword_block} 지도 대중교통 주차 이동 동선".strip(),
        f"{region} {keyword_block} 주변 {meal_preference} 가족 식당 카페".strip(),
        f"{region} {family_type} {access_terms} 실내 행사 박물관 미술관".strip(),
    ]

    if intent:
        queries[0] = f"{region} {intent} 행사 축제 전시 체험 추천".strip()
        queries[1] = f"{region} {date_hints or intent} 날씨".strip()
        queries[2] = f"{region} {intent} 지도 대중교통 주변 식당".strip()

    if broaden_search:
        queries.extend(
            [
                f"{region} 가족 나들이 행사 추천".strip(),
                f"{region} 아이 부모님과 가볼만한 곳 실내".strip(),
                f"{region} 행사장 주변 가족 식당 지도".strip(),
            ]
        )
    else:
        if budget_level != "상관없음":
            queries.append(f"{region} {budget_level} 가성비 놀거리".strip())
        if mobility != "상관없음":
            queries.append(f"{region} {mobility} 이동 쉬운 곳".strip())

    seen: List[str] = []
    for query in queries:
        cleaned = _normalize_text(query)
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen[:6]


def _has_booking_url(results: Sequence[Dict[str, object]]) -> bool:
    for result in results:
        href = str(result.get("reservation_url") or result.get("href") or "")
        if href and href != "None":
            return True
    return False


class RetrieverAgent:
    """DuckDuckGo 멀티쿼리 검색과 초기 정제를 담당한다."""

    def __init__(self, enable_rag: bool = True):
        self.role = AgentType.RETRIEVER
        self.enable_rag = enable_rag
        self.logger = setup_logger(f"{__name__}.{self.__class__.__name__}")

    def run(self, state: TodayWhatState) -> TodayWhatState:
        log_agent_input(self.logger, self.role, state)

        new_state = deepcopy(state)
        parsed_context = dict(new_state.get("parsed_context", {}))
        constraints_memory = dict(new_state.get("constraints_memory", {}))
        decision_memory = list(new_state.get("decision_memory", []))
        broaden_search = constraints_memory.get("broaden_search", "false") == "true"

        queries = _build_queries(parsed_context, broaden_search=broaden_search)
        context_terms = [
            value
            for value in [
                parsed_context.get("region", ""),
                parsed_context.get("companion", ""),
                parsed_context.get("weather", ""),
                parsed_context.get("time_slot", ""),
                parsed_context.get("budget_level", ""),
                parsed_context.get("family_type", ""),
                parsed_context.get("meal_preference", ""),
            ]
            if value and value != "상관없음"
        ]
        context_terms.extend(parsed_context.get("keywords", []) or [])
        context_terms.extend(parsed_context.get("date_hints", []) or [])
        context_terms.extend(parsed_context.get("accessibility_needs", []) or [])
        prompt_bundle = build_retriever_prompt(parsed_context, queries[0] if queries else "")

        retrieval_context = ""
        retrieval_mode = "rag_disabled" if not self.enable_rag else "direct_context_search"
        primary_query = queries[0] if queries else ""
        if primary_query and self.enable_rag:
            try:
                retrieval_context = invoke_with_tool_calls(
                    system_prompt=str(prompt_bundle["system_prompt"]),
                    user_prompt=str(prompt_bundle["user_prompt"]),
                    tools=[search_outing_context_tool],
                    logger=self.logger,
                    max_iterations=2,
                )
                retrieval_mode = "tool_calling"
            except Exception as exc:  # pragma: no cover - runtime safety
                self.logger.warning(f"[Retriever fallback] tool calling unavailable: {exc}")
                retrieval_context = search_with_context(primary_query, max_results=4)

        search_results = []
        if self.enable_rag:
            search_results = search_outing_candidates(
                queries=queries,
                max_results_per_query=4 if broaden_search else 3,
                context_terms=context_terms,
            )

        if self.enable_rag and not search_results and not broaden_search:
            fallback_queries = _build_queries(parsed_context, broaden_search=True)
            search_results = search_outing_candidates(
                queries=fallback_queries,
                max_results_per_query=4,
                context_terms=context_terms,
            )
            queries = fallback_queries
            broaden_search = True

        new_state["search_queries"] = queries
        new_state["raw_search_results"] = search_results
        parsed_context["result_count"] = len(search_results)
        parsed_context["query_count"] = len(queries)
        parsed_context["search_context"] = retrieval_context
        parsed_context["search_strategy"] = {
            "role": str(prompt_bundle["role"]),
            "few_shot_count": len(prompt_bundle["few_shot_examples"]),
            "tool_calling_used": retrieval_mode == "tool_calling",
            "context_mode": retrieval_mode,
        }
        new_state["parsed_context"] = parsed_context
        constraints_memory["broaden_search"] = "true" if broaden_search else "false"
        constraints_memory["retry_attempts"] = constraints_memory.get("retry_attempts", "0")
        constraints_memory["has_booking_link"] = "true" if _has_booking_url(search_results) else "false"
        constraints_memory["result_count"] = str(len(search_results))
        constraints_memory["search_context_mode"] = retrieval_mode
        new_state["constraints_memory"] = constraints_memory
        new_state["current_step"] = self.role

        messages = list(new_state.get("messages", []))
        messages.append(
            {
                "role": self.role,
                "content": (
                    f"검색 쿼리 {len(queries)}개 생성, 후보 {len(search_results)}개 수집 | "
                    f"role_prompt={prompt_bundle['role']} few_shot={len(prompt_bundle['few_shot_examples'])} "
                    f"context_mode={retrieval_mode}"
                ),
            }
        )
        new_state["messages"] = messages[-20:]

        decision_memory.append(
            "RETRIEVER: "
            f"queries={len(queries)}, results={len(search_results)}, broaden={broaden_search}"
        )
        decision_memory.append(
            "RETRIEVER_TOOLING: "
            f"role={prompt_bundle['role']}, few_shot={len(prompt_bundle['few_shot_examples'])}, mode={retrieval_mode}"
        )
        new_state["decision_memory"] = decision_memory[-12:]

        log_agent_output(
            self.logger,
            self.role,
            {"queries": queries, "results": len(search_results)},
        )
        return new_state
