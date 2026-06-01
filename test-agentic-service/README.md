# 함께 갈래

`함께 갈래`는 가족 구성원, 날짜, 지역, 이동 조건을 바탕으로 국내 행사와 식당/카페, 날씨/지도 확인 포인트, 하루 일정표를 함께 제안하는 에이전틱 서비스입니다.

## 핵심 경험
- 한 줄 입력으로 `가족 구성 + 기간 + 지역 + 관심사 + 이동/식사 조건`을 해석합니다.
- DuckDuckGo/RAG 기반 멀티쿼리 검색만 사용해 행사, 날씨, 지도, 식당 정보를 수집합니다.
- 별도 공공데이터, 지도, 날씨, 식당 API 클라이언트는 사용하지 않습니다.
- 고령자 동반, 초등학생 동반, 3대 가족 등 가족 유형별 적합도와 주의사항을 계산합니다.
- 추천 카드, 오전/점심/오후/휴식 일정표, 출처/예약 링크, 방문 전 확인 메모를 제공합니다.

## 워크플로우
```text
User Input
 -> ContextAnalyzer
 -> Retriever
 -> Curator
 -> Planner
 -> ResponseComposer
 -> UI / API
```

## 응답 구조
최종 `final_plan`은 아래 키를 항상 포함합니다.

- `summary`
- `situation_tags`
- `recommendations`
- `timeline`
- `route_summary`
- `booking_links`
- `notes`
- `follow_up_prompt`
- `fallback_option`
- `quick_tips`

각 추천 항목은 아래 필드를 가집니다.

- `name`
- `category`
- `area`
- `why_fit`
- `indoor_outdoor`
- `estimated_cost`
- `best_for`
- `fit_score`
- `family_fit`
- `accessibility_notes`
- `meal_suggestion`
- `weather_notes`
- `map_search_hint`
- `caution_notes`
- `source_url`
- `reservation_url`

## 기술 구성
- LangGraph: 상태 그래프와 멀티스텝 라우팅
- LangChain Core / OpenAI: 선택적 LLM 및 tool-call 기반 확장 지점
- DuckDuckGo Search: 행사, 날씨, 지도, 식당 검색 수집
- FAISS: 선택적 로컬 지식 검색 유틸
- Streamlit: 탐색형 UI
- FastAPI: API 엔드포인트

## API
### `GET /api/health`
```json
{"status": "ok"}
```

### `POST /api/plan`
### `POST /recommend/events`
요청 예시:
```json
{
  "user_query": "이번 주 토요일에 80대 부모님과 서울 근교에서 오래 걷지 않고 갈 만한 행사 추천해줘",
  "region": "서울 근교",
  "companion": "부모님",
  "weather": "상관없음",
  "time_slot": "하루 종일",
  "budget_level": "보통",
  "mobility": "도보 위주",
  "family_members": ["80대 부모님"],
  "date_range": "이번 주 토요일",
  "interests": ["전시", "체험"],
  "meal_preference": "조용한 점심 식당",
  "enable_rag": true,
  "thread_id": null
}
```

## 실행 방법
루트 `.env`에 Azure OpenAI 관련 환경 변수를 준비합니다.

```bash
AOAI_API_KEY=...
AOAI_ENDPOINT=...
AOAI_DEPLOY_GPT4O=...
AOAI_API_VERSION=...
AOAI_EMBEDDING_DEPLOYMENT=...
```

앱 실행:
```bash
cd test-agentic-service
chmod +x run.sh
./run.sh
```

API 실행:
```bash
cd test-agentic-service
./venv/bin/uvicorn app.api.main:app --host 0.0.0.0 --port 8000
```

## 테스트
```bash
cd test-agentic-service
./venv/bin/python -m unittest discover -s tests -v
```
