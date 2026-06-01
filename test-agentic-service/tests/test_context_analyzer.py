import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
APP_DIR = ROOT_DIR / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from workflow.agents.context_analyzer_agent import ContextAnalyzerAgent


class ContextAnalyzerTests(unittest.TestCase):
    def test_extracts_elderly_family_context_from_user_query(self):
        agent = ContextAnalyzerAgent(enable_rag=False)
        state = {
            "user_query": "이번 주 토요일에 80대 부모님과 서울 근교에서 오래 걷지 않고 갈 만한 행사 추천해줘. 점심도 같이 알려줘",
            "region": "서울",
            "companion": "상관없음",
            "weather": "상관없음",
            "time_slot": "상관없음",
            "budget_level": "보통",
            "mobility": "상관없음",
            "parsed_context": {},
            "search_queries": [],
            "raw_search_results": [],
            "curated_candidates": [],
            "final_plan": {},
            "decision_memory": [],
            "constraints_memory": {},
            "messages": [],
            "current_step": "",
            "completed": False,
        }

        new_state = agent.run(state)

        self.assertEqual(new_state["region"], "서울 근교")
        self.assertEqual(new_state["companion"], "부모님")
        self.assertEqual(new_state["mobility"], "도보 위주")
        self.assertEqual(new_state["parsed_context"]["family_type"], "elderly_parents")
        self.assertIn("80대", new_state["parsed_context"]["age_group_hints"])
        self.assertIn("이번 주 토요일", new_state["parsed_context"]["date_hints"])
        self.assertIn("행사", new_state["parsed_context"]["interest_hints"])
        self.assertIn("점심", new_state["parsed_context"]["meal_preference"])
        self.assertIn("짧은 이동", new_state["parsed_context"]["accessibility_needs"])
        self.assertEqual(new_state["parsed_context"]["prompt_strategy"]["role"], "Context Analyzer")
        self.assertEqual(new_state["parsed_context"]["prompt_strategy"]["few_shot_count"], 2)
        self.assertIn("CONTEXT_ANALYZER_PROMPT", "\n".join(new_state["decision_memory"]))
        self.assertEqual(new_state["current_step"], "CONTEXT_ANALYZER")

    def test_extracts_elementary_child_context(self):
        agent = ContextAnalyzerAgent(enable_rag=False)
        state = {
            "user_query": "초등학생 딸과 다음 주말에 갈 만한 체험형 행사를 추천해줘. 교육적이면 좋고 아이가 좋아할 식당도 알려줘",
            "region": "서울",
            "companion": "상관없음",
            "weather": "상관없음",
            "time_slot": "상관없음",
            "budget_level": "보통",
            "mobility": "상관없음",
            "parsed_context": {},
            "search_queries": [],
            "raw_search_results": [],
            "curated_candidates": [],
            "final_plan": {},
            "decision_memory": [],
            "constraints_memory": {},
            "messages": [],
            "current_step": "",
            "completed": False,
        }

        new_state = agent.run(state)

        self.assertEqual(new_state["companion"], "아이")
        self.assertEqual(new_state["parsed_context"]["family_type"], "elementary_child")
        self.assertIn("초등학생", new_state["parsed_context"]["age_group_hints"])
        self.assertIn("체험", new_state["parsed_context"]["interest_hints"])
        self.assertIn("교육", new_state["parsed_context"]["interest_hints"])
        self.assertIn("아이 친화", new_state["parsed_context"]["meal_preference"])


if __name__ == "__main__":
    unittest.main()
