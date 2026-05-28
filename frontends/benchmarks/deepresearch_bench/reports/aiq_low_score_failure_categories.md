# AIQ 낮은 점수 실패 유형 분류

## 범위

이 문서는 AIQ-only DeepResearch Bench RACE 분석에서 반복적으로 보인 낮은 점수 원인을 묶어서 정리한 것이다.

기준 실행:

- 실행 결과: `drb-ensemble-gemini-3.1-flash-lite-medium-c5`
- 검색 백엔드: Tavily
- 공식 RACE 결과: `/tmp/deep_research_bench_official/results/race/aiq-gemini-3.1-flash-lite-medium-c5-full-tavily`
- 전체 RACE 점수: `0.4545`

아래 분류는 주제 분류가 아니라 실패 모드 분류다. 즉, 어떤 질문이었는지가 아니라 AIQ가 답변을 만드는 과정에서 무엇을 놓쳤는지를 기준으로 나눴다.

## 1. 구조화 산출물 보존 실패

기존 분류의 `포괄적 항목 coverage 손실`과 `명시적 schema 보존 실패`를 묶은 유형이다.

### 증상

사용자는 표, ranking, taxonomy, 비교 matrix 같은 구조화 산출물을 원했는데, AIQ는 이를 보고서식 narrative로 압축했다.

자주 나타나는 신호:

- `top 10`
- `3-5개 방향`
- `2-3개 회사`
- `9계층`
- `2020-2050`
- `각 회사별 A/B/C/D 비교`
- 제품/회사/플러그인/캐릭터/연구그룹별 inventory

### 대표 케이스

- `91`: Saint Seiya의 갑옷 class, 세력, 캐릭터, power, technique, arc, fate.
- `66`: Notion의 table, kanban, calendar, list view를 대체할 수 있는 Obsidian plugin.
- `83`: tablet-style payment/SaaS hardware의 제조사, 모델, 구성, 가격, 설치대수, 지역.
- `2`: 글로벌 보험사 top 10과 financing, credibility, growth, dividend, China potential.
- `12`: 물 기업 기술혁신 top 10, 경제효과, 중국 비교, 3-5개 미래 방향.
- `1`: 중국 9계층과 중산층 특징, 규모, 재력.
- `15`: quantum network 연구그룹과 top 10 비교.

### 추정 원인

AIQ가 이 작업을 `구조화 artifact 구성`이 아니라 `좋은 보고서 작성`으로 처리했다.

필요했던 흐름은 먼저 대상 universe를 잡고, 후보를 모으고, row/column 단위로 evidence를 채운 뒤, 빠진 칸을 다시 조사하는 방식이다. 실제 답변은 주제 조사를 한 뒤 landscape를 요약하는 쪽에 가까웠다.

그래서 검색 결과가 일부 있어도 최종 답변에서 entity-by-entity coverage, explicit count, 비교 column이 사라졌다.

### 검색 품질 관점

검색이 관련 자료를 찾는 것만으로는 부족했다. 검색 자체가 `빈 artifact cell을 채우는 방식`으로 돌지 않았다.

예를 들어 `top 10 companies x 6 dimensions`라면 industry overview가 아니라 annual report, investor presentation, filing, ranking dataset, official statistics처럼 비교 가능한 source가 필요하다.

## 2. 사용자 분류축 재해석

### 증상

사용자가 준 category system을 유지하지 않고, AIQ가 자기식의 더 추상적인 framework로 바꿨다.

답변은 더 세련돼 보일 수 있지만, 사용자가 물어본 좌표계에서 벗어난다.

### 대표 케이스

- `39`: 사용자는 게임 타입별 user profile을 원했지만, AIQ는 추상적인 player archetype으로 재구성했다.
- `91`: 사용자는 Saint Seiya의 갑옷 class, 캐릭터, power, technique, arc, fate를 원했지만, AIQ는 canon scope와 methodology로 시작했다.
- `66`: 사용자는 Notion view type을 대체할 Obsidian plugin을 원했지만, AIQ는 architecture와 query engine을 강조했다.
- `70`: 사용자는 Servlet에서 Spring Boot까지의 evolution을 원했지만, AIQ는 JSP, Struts, Spring MVC 같은 중간 세대를 압축했다.

### 추정 원인

LLM이 synthesis와 abstraction으로 수렴하면서 사용자의 category를 보존해야 할 기본 구조로 보지 않았다.

사용자 category는 장식적 목차가 아니라 사용자의 mental model인 경우가 많다. 게임 개발자에게는 genre가 분석 좌표계이고, Obsidian 사용자에게는 view별 기능 충족 여부가 핵심이다.

### 검색 품질 관점

검색도 사용자 category가 아니라 모델이 만든 추상 framework를 따라간 것으로 보인다.

예를 들어 게임 유저 분석에서는 generic player motivation theory만 볼 것이 아니라 RPG, FPS, MOBA, casual, strategy 등 장르별로 따로 case와 user pattern을 모아야 했다.

## 3. 실무 Detail 부족

### 증상

답변이 개념 설명에는 성공했지만, 설계/구현/운영/제조/검증에 바로 쓸 수 있는 수준까지 내려가지 못했다.

자주 빠진 detail:

- procedure
- configuration
- process chain
- validation metric
- failure mode
- quality control
- tradeoff
- rollout plan
- experiment design

### 대표 케이스

- `65`: modern control theory를 적용한 농업 3D reconstruction과 phenotyping.
- `68`: Kubernetes node count 동적 조정.
- `70`: Servlet에서 Spring Boot까지의 engineering evolution.
- `86`: NEV hollow motor shaft 제조 기술.

### 추정 원인

AIQ가 topic-relevant material을 가져온 뒤 conceptual report로 정리했다. evidence를 operator, engineer, researcher, manufacturer가 사용할 수 있는 practical artifact로 바꾸는 단계가 약했다.

즉, “무엇인가”는 설명했지만 “어떻게 설계/구현/운영/검증할 것인가”까지 충분히 내려가지 못했다.

### 검색 품질 관점

케이스별로 원인이 조금 다르다.

- `65`: 검색 품질은 중상. PMC, ScienceDirect, MDPI, Springer, IEEE, Frontiers 등이 나왔다. 다만 calibration, validation, experiment, metric을 포함한 design report로 변환하지 못했다.
- `68`: 검색 품질은 중간. KEDA, Datadog, Learnkube, StackOverflow, vendor blog 등이 나왔지만 Kubernetes, Karpenter, Prometheus Adapter, KEDA, cloud-provider docs 같은 primary source 비중이 약했다.
- `70`: 검색 품질은 낮음. LinkedIn, Medium, GeeksForGeeks, BMC blog, StackOverflow 비중이 높았다. 깊은 framework evolution 답변을 만들기에는 source quality가 약했다.
- `86`: 검색 품질은 중상. ScienceDirect, Springer, SAE, ASME, MDPI, IEEE 등이 나왔다. 다만 NDT, tolerance, yield, cost tradeoff 같은 operational process-chain detail을 충분히 추출하지 못했다.

## 4. 근거 밀도 부족: Corpus와 정량 Data

기존 분류의 `corpus/case-study 폭 부족`과 `quant/data density 부족`을 묶은 유형이다.

### 증상

답변에 배경 설명과 이론적 framing은 있지만, 실제 근거의 폭이나 밀도가 부족했다.

두 가지 형태가 있다.

1. 사례/corpus 부족: 작품, 학자, 강의, 연구, 교육 사례 수가 적다.
2. 정량 data 부족: 시장 규모, 성장률, 가격, 설치대수, 인구, 재무지표가 비교 가능한 숫자로 충분히 제시되지 않는다.

### 대표 케이스

Corpus/case-study 쪽:

- `79`: MENA films with transgender themes.
- `29`: 1950년대 이후 중국 고대문학 연구자.
- `23`: 전국 1등 교육혁신/청년교사 경진대회 강의.
- `32`: 1937-1949 중국 역사학 연구.
- `71`: 글로벌 K-12 education case와 현장 교사 관점.

정량 data 쪽:

- `2`: 글로벌 보험사 growth, dividend, rating, asset, China potential.
- `12`: 물 기업 기술혁신의 economic benefit scale과 commercialization result.
- `51`: 일본 고령자 인구와 2020-2050 산업별 소비 잠재력.
- `61`: 고등어 가격 dynamics의 시장별/시계열 자료.
- `83`: POS hardware price range, installed base, regional penetration.
- `1`: 중국 계층별 income, wealth, population scale.

### 추정 원인

AIQ가 broad theory, trend, summary를 먼저 찾고, corpus discovery나 data acquisition을 별도 단계로 충분히 수행하지 않았다.

사례형 질문에서는 후보 corpus를 넓게 모은 뒤 inclusion/exclusion 기준으로 선별해야 했다. 정량형 질문에서는 value, unit, source, date, geography, confidence를 같이 보존해야 했다.

하지만 실제 답변은 몇 개 사례를 언급하거나 “성장세가 높다”, “잠재력이 크다”, “가격 변동성이 있다” 같은 정성 표현으로 마무리되는 경우가 많았다.

### 검색 품질 관점

Corpus형 질문에는 film festival page, official competition result, scholar profile, institutional CV, bibliography, classroom case-study report 같은 source가 필요하다.

정량형 질문에는 annual report, investor presentation, official statistics, government dataset, OECD/UN/World Bank/FAO, exchange filing, price time series, market-size forecast PDF 같은 data-bearing source가 필요하다.

generic trend summary, SEO blog, PR article, unsourced list만으로는 이 유형의 질문을 충분히 답하기 어렵다.

## 공통 Architecture 결론

공통 문제는 단순히 답변 길이가 아니다. 더 깊은 문제는 시스템이 deep research를 `prose generation`으로 처리하는 경향이다.

낮은 점수 케이스에서는 deep research를 `artifact construction`으로 다뤄야 한다.

필요한 방향:

1. deliverable contract를 추론한다.
2. structured research state를 만든다.
3. missing evidence를 채우는 방향으로 검색한다.
4. 사용자 category와 명시 schema를 보존한다.
5. evidence에서 section을 렌더링한다.
6. 최종 조립 과정에서 artifact를 압축해 없애지 않는다.

section writer 설계는 좋은 방향이지만, structured evidence와 section spec이 같이 있어야 한다. 그렇지 않으면 section writer도 작은 narrative report를 생성할 뿐이다.
