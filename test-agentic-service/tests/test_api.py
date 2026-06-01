import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
APP_DIR = ROOT_DIR / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from api.main import app


class _FakeGraph:
    def invoke(self, state, config=None):
        state = dict(state)
        state["completed"] = True
        state["current_step"] = "RESPONSE_COMPOSER"
        state["final_plan"] = {
            "summary": "부모님과 가기 좋은 실내 행사를 추천합니다.",
            "recommendations": [{"name": "테스트 전시", "fit_score": 88, "reservation_url": "https://example.com/book"}],
            "timeline": [{"time": "10:30", "title": "전시 보기"}],
            "route_summary": "실제 이동시간은 지도 검색 기준으로 확인",
            "booking_links": ["https://example.com/book"],
            "notes": [],
            "follow_up_prompt": "취향을 더 알려주면 다시 추천할게요.",
            "situation_tags": ["부모님", "행사"],
        }
        return state


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")

    @patch("api.main.create_today_what_graph")
    def test_create_plan(self, mock_create_graph):
        mock_create_graph.return_value = _FakeGraph()

        payload = {
            "user_query": "80대 부모님과 갈 만한 서울 근교 행사 추천해줘",
            "region": "서울 근교",
            "companion": "부모님",
            "weather": "상관없음",
            "time_slot": "하루 종일",
            "budget_level": "보통",
            "mobility": "대중교통",
            "family_members": ["80대 부모님"],
            "date_range": "이번 주 토요일",
            "interests": ["전시", "체험"],
            "meal_preference": "조용한 점심 식당",
            "enable_rag": True,
        }
        res = self.client.post("/api/plan", json=payload)

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["result"]["completed"])
        self.assertEqual(body["result"]["final_plan"]["recommendations"][0]["name"], "테스트 전시")

    @patch("api.main.create_today_what_graph")
    def test_recommend_events_alias(self, mock_create_graph):
        mock_create_graph.return_value = _FakeGraph()

        payload = {
            "user_query": "초등학생 딸과 다음 주말 체험형 행사 추천해줘",
            "region": "서울",
            "companion": "아이",
            "enable_rag": True,
        }
        res = self.client.post("/recommend/events", json=payload)

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["result"]["completed"])

    def test_create_plan_validation_error(self):
        res = self.client.post("/api/plan", json={"user_query": ""})
        self.assertEqual(res.status_code, 422)


if __name__ == "__main__":
    unittest.main()
