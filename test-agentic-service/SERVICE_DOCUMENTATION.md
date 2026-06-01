# 함께 갈래 서비스 문서

## 1. 서비스 개요
`함께 갈래`는 가족 구성원, 날짜, 지역, 이동 조건을 입력하면 가족에게 맞는 국내 행사와 주변 식당/카페, 날씨/지도 확인 포인트, 시간대별 하루 일정을 제안하는 서비스입니다.

핵심 목표는 아래와 같습니다.
- 가족 구성원별 검색 피로를 줄인다.
- 행사, 식당, 날씨, 지도 확인 포인트를 한 번에 묶는다.
- 추천에서 끝나지 않고 실행 가능한 하루 일정표를 제시한다.
- 외부 API 없이 DuckDuckGo/RAG 검색 결과만 사용한다.

## 2. 사용자 입력 모델
- `user_query`: 자연어 요청
- `region`: 기본 검색 권역
- `companion`: 가족, 부모님, 아이, 3대 가족, 연인, 친구, 혼자, 상관없음
- `weather`: 맑음, 비, 흐림, 눈, 상관없음
- `time_slot`: 오전, 오후, 저녁, 하루 종일, 상관없음
- `budget_level`: 가볍게, 보통, 여유, 상관없음
- `mobility`: 도보 위주, 대중교통, 택시 가능, 상관없음
- `family_members`: 선택 가족 구성원 목록
- `date_range`: 선택 기간
- `interests`: 선택 관심사 목록
- `meal_preference`: 선택 식사 선호

## 3. 에이전트 구조
### ContextAnalyzer
- 자연어에서 지역, 가족 구성, 연령대, 날짜, 관심사, 식사 선호, 접근성 요구를 추출합니다.
- `parsed_context`에 `family_type`, `age_group_hints`, `date_hints`, `interest_hints`, `meal_preference`, `accessibility_needs`를 채웁니다.

### Retriever
- DuckDuckGo/RAG 검색 쿼리만 생성합니다.
- 행사 검색, 날씨 검색, 지도/이동 검색, 주변 식당 검색을 모두 웹/RAG 검색으로 처리합니다.
- 공공데이터, 지도, 날씨, 식당, 교통 API 클라이언트는 만들지 않습니다.

### Curator
- 검색 결과를 중복 제거하고 가족 적합도 기준으로 추천 카드 3~5개를 구성합니다.
- 추천 카드에는 `fit_score`, `family_fit`, `accessibility_notes`, `meal_suggestion`, `weather_notes`, `map_search_hint`, `caution_notes`를 포함합니다.

### Planner
- 추천 카드를 오전/점심/오후/휴식 흐름의 일정표로 변환합니다.
- 실제 거리, 날씨, 영업시간은 검색 결과 기준으로 방문 전 확인해야 한다고 안내합니다.

### ResponseComposer
- `final_plan` 필수 키와 가족 적합도 필드를 보정합니다.
- 후보가 부족할 때도 실내 행사, 체험형 행사, 가족 식당/카페 fallback을 채웁니다.

## 4. 검색 정책
- 모든 최신성 정보는 DuckDuckGo/RAG 검색 결과와 출처 링크 기반으로만 처리합니다.
- `RAG_MODE`는 `web`, `vector`, `hybrid`를 지원하지만 외부 API 연동은 없습니다.
- 검색 결과만으로 확정하기 어려운 날씨, 거리, 영업시간, 접근성은 “방문 전 확인 필요”로 표시합니다.

## 5. UI 구조
- 상단 히어로: 서비스 설명과 가족 행사 추천 문구
- 입력 패널: 자연어 요청과 가족 시나리오 프리셋
- 사이드바: 이어하기, DuckDuckGo/RAG 토글, 로그, 최근 메모리
- 결과 영역: 요약 카드, 가족 행사 추천 카드, 하루 일정표, 검색 링크/확인 메모

## 6. API 계약
### Health
- `GET /api/health`
- 응답: `{"status": "ok"}`

### Plan
- `POST /api/plan`
- 기존 호환 엔드포인트입니다.

### Event Recommendation
- `POST /recommend/events`
- `/api/plan`과 같은 워크플로우를 호출하는 가족 행사 추천 별칭입니다.

## 7. 검증
```bash
cd test-agentic-service
./venv/bin/python -m unittest discover -s tests -v
```
