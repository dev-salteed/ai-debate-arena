import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[1]
APP_DIR = ROOT_DIR / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from workflow.agents.curator_agent import CuratorAgent
from workflow.agents.retriever_agent import RetrieverAgent


class RetrievalAndCurationTests(unittest.TestCase):
    @patch("workflow.agents.retriever_agent.invoke_with_tool_calls")
    @patch("workflow.agents.retriever_agent.search_outing_candidates")
    def test_retriever_builds_multiple_queries_and_collects_results(self, mock_search_outing_candidates, mock_invoke_with_tool_calls):
        mock_invoke_with_tool_calls.return_value = "웹/벡터 통합 컨텍스트"
        mock_search_outing_candidates.return_value = [
            {
                "title": "서울 근교 실내 전시 추천",
                "body": "부모님과 무리 없이 가기 좋은 실내 전시 공간",
                "href": "https://example.com/exhibit",
                "reservation_url": "https://example.com/exhibit/book",
                "category": "전시",
                "area": "서울 근교",
                "score": 7.5,
            }
        ]
        agent = RetrieverAgent(enable_rag=True)
        state = {
            "user_query": "이번 주 토요일에 80대 부모님과 서울 근교 행사 추천해줘",
            "region": "서울 근교",
            "companion": "부모님",
            "weather": "비",
            "time_slot": "하루 종일",
            "budget_level": "보통",
            "mobility": "대중교통",
            "parsed_context": {
                "region": "서울 근교",
                "companion": "부모님",
                "weather": "비",
                "time_slot": "하루 종일",
                "budget_level": "보통",
                "mobility": "대중교통",
                "intent": "이번 주 토요일에 80대 부모님과 서울 근교 행사 추천해줘",
                "keywords": ["행사", "전시"],
                "family_type": "elderly_parents",
                "date_hints": ["이번 주 토요일"],
                "accessibility_needs": ["짧은 이동", "휴식 공간"],
                "meal_preference": "조용한 점심 식당",
            },
            "search_queries": [],
            "raw_search_results": [],
            "curated_candidates": [],
            "final_plan": {},
            "decision_memory": [],
            "constraints_memory": {"retry_attempts": "0", "broaden_search": "false"},
            "messages": [],
            "current_step": "CONTEXT_ANALYZER",
            "completed": False,
        }

        new_state = agent.run(state)

        self.assertGreaterEqual(len(new_state["search_queries"]), 3)
        self.assertTrue(any("날씨" in query for query in new_state["search_queries"]))
        self.assertTrue(any("지도" in query and "식당" in query for query in new_state["search_queries"]))
        self.assertEqual(len(new_state["raw_search_results"]), 1)
        self.assertEqual(new_state["constraints_memory"]["has_booking_link"], "true")
        self.assertEqual(new_state["constraints_memory"]["search_context_mode"], "tool_calling")
        self.assertEqual(new_state["parsed_context"]["search_context"], "웹/벡터 통합 컨텍스트")
        self.assertTrue(new_state["parsed_context"]["search_strategy"]["tool_calling_used"])
        mock_invoke_with_tool_calls.assert_called_once()

    def test_curator_returns_three_to_five_recommendations(self):
        agent = CuratorAgent(enable_rag=True)
        state = {
            "user_query": "80대 부모님과 서울 근교에서 무리 없이 갈 행사 추천해줘",
            "region": "서울 근교",
            "companion": "부모님",
            "weather": "비",
            "time_slot": "저녁",
            "budget_level": "보통",
            "mobility": "대중교통",
            "parsed_context": {
                "region": "서울 근교",
                "companion": "부모님",
                "weather": "비",
                "budget_level": "보통",
                "family_type": "elderly_parents",
                "accessibility_needs": ["짧은 이동", "휴식 공간"],
                "meal_preference": "조용한 점심 식당",
                "search_context": "=== 웹 검색 결과 ===\n서울 근교 실내 전시와 조용한 한식당을 우선 추천합니다.",
            },
            "search_queries": ["서울 근교 부모님 행사 날씨 지도 식당"],
            "raw_search_results": [
                {
                    "title": "서울 근교 전시 추천",
                    "body": "부모님과 무리 없이 보기 좋은 실내 전시 공간",
                    "href": "https://example.com/exhibit",
                    "reservation_url": "https://example.com/exhibit/book",
                    "category": "전시",
                    "area": "서울 근교",
                    "score": 7.5,
                },
                {
                    "title": "서울 근교 한식당",
                    "body": "부모님과 점심 먹기 좋은 조용한 식당",
                    "href": "https://example.com/cafe",
                    "reservation_url": "",
                    "category": "식당",
                    "area": "서울 근교",
                    "score": 6.3,
                },
            ],
            "curated_candidates": [],
            "final_plan": {},
            "decision_memory": [],
            "constraints_memory": {"retry_attempts": "0", "broaden_search": "false"},
            "messages": [],
            "current_step": "RETRIEVER",
            "completed": False,
        }

        new_state = agent.run(state)

        self.assertGreaterEqual(len(new_state["curated_candidates"]), 3)
        self.assertLessEqual(len(new_state["curated_candidates"]), 5)
        self.assertIn("why_fit", new_state["curated_candidates"][0])
        self.assertIn("fit_score", new_state["curated_candidates"][0])
        self.assertIn("family_fit", new_state["curated_candidates"][0])
        self.assertIn("meal_suggestion", new_state["curated_candidates"][0])
        self.assertIn("weather_notes", new_state["curated_candidates"][0])
        self.assertIn("map_search_hint", new_state["curated_candidates"][0])
        self.assertIn("검색 결과", new_state["curated_candidates"][0]["why_fit"])
        self.assertTrue(new_state["parsed_context"]["search_context_applied_to_curation"])
        self.assertEqual(new_state["current_step"], "CURATOR")


if __name__ == "__main__":
    unittest.main()
