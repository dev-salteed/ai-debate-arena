import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
APP_DIR = ROOT_DIR / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from workflow.agents.planner_agent import PlannerAgent
from workflow.agents.response_composer_agent import ResponseComposerAgent


class PlannerAndResponseTests(unittest.TestCase):
    def test_planner_creates_required_final_plan_keys(self):
        planner = PlannerAgent(enable_rag=True)
        state = {
            "user_query": "80대 부모님과 서울 근교에서 무리 없이 갈 행사 추천해줘",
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
                "keywords": ["행사", "전시"],
                "family_type": "elderly_parents",
                "date_hints": ["이번 주 토요일"],
                "meal_preference": "조용한 점심 식당",
                "search_context": "=== 웹 검색 결과 ===\n서울 근교 실내 전시와 조용한 한식당이 함께 언급됩니다.",
            },
            "search_queries": [],
            "raw_search_results": [],
            "curated_candidates": [
                {"name": "전시 A", "category": "전시", "area": "서울 근교", "why_fit": "부모님과 실내 관람하기 좋아요", "meal_suggestion": "주변 조용한 점심 식당 검색", "reservation_url": "https://a"},
                {"name": "한식당 B", "category": "식당", "area": "서울 근교", "why_fit": "점심과 휴식에 좋아요", "meal_suggestion": "조용한 한식당 검색", "reservation_url": ""},
                {"name": "박물관 C", "category": "박물관", "area": "서울 근교", "why_fit": "이동 부담이 적어요", "meal_suggestion": "근처 카페 검색", "reservation_url": "https://c"},
            ],
            "final_plan": {},
            "decision_memory": [],
            "constraints_memory": {},
            "messages": [],
            "current_step": "CURATOR",
            "completed": False,
        }

        new_state = planner.run(state)
        final_plan = new_state["final_plan"]

        self.assertIn("summary", final_plan)
        self.assertIn("recommendations", final_plan)
        self.assertIn("timeline", final_plan)
        self.assertIn("route_summary", final_plan)
        self.assertIn("booking_links", final_plan)
        self.assertGreaterEqual(len(final_plan["timeline"]), 3)
        self.assertTrue(any("점심" in item["title"] or "점심" in item["detail"] for item in final_plan["timeline"]))
        self.assertIn("지도 검색", final_plan["route_summary"])
        self.assertIn("PLANNER_PROMPT", "\n".join(new_state["decision_memory"]))
        self.assertIn("role_prompt=Planner", new_state["messages"][-1]["content"])
        self.assertTrue(any("검색 컨텍스트 반영" in note for note in final_plan["notes"]))

    def test_response_composer_fills_missing_structure(self):
        composer = ResponseComposerAgent(enable_rag=True)
        state = {
            "user_query": "가족과 갈 만한 행사 추천해줘",
            "region": "서울",
            "companion": "가족",
            "weather": "상관없음",
            "time_slot": "오후",
            "budget_level": "가볍게",
            "mobility": "도보 위주",
            "parsed_context": {"region": "서울", "companion": "가족", "weather": "상관없음", "time_slot": "오후"},
            "search_queries": [],
            "raw_search_results": [],
            "curated_candidates": [{"name": "서울 가족 행사", "category": "전시", "area": "서울", "why_fit": "가족과 보기 좋음", "source_url": "https://example.com"}],
            "final_plan": {"summary": "가볍게 갈 만한 곳을 골랐어요."},
            "decision_memory": [],
            "constraints_memory": {},
            "messages": [],
            "current_step": "PLANNER",
            "completed": False,
        }

        new_state = composer.run(state)
        final_plan = new_state["final_plan"]

        self.assertTrue(new_state["completed"])
        self.assertGreaterEqual(len(final_plan["recommendations"]), 3)
        self.assertIn("family_fit", final_plan["recommendations"][0])
        self.assertIn("map_search_hint", final_plan["recommendations"][0])
        self.assertGreaterEqual(len(final_plan["timeline"]), 3)
        self.assertIn("follow_up_prompt", final_plan)
        self.assertEqual(final_plan["prompt_strategy"]["role"], "Response Composer")
        self.assertIn("RESPONSE_COMPOSER_PROMPT", "\n".join(new_state["decision_memory"]))


if __name__ == "__main__":
    unittest.main()
