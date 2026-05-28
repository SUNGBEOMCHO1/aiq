# AIQ 낮은 점수 실패 유형 분류

## 범위

이 문서는 AIQ-only DeepResearch Bench RACE 분석에서 반복적으로 보인 낮은 점수 원인을 6개 실패 유형으로 정리한 것이다.

기준 실행:

- 실행 결과: `drb-ensemble-gemini-3.1-flash-lite-medium-c5`
- 검색 백엔드: Tavily
- 공식 RACE 결과: `/tmp/deep_research_bench_official/results/race/aiq-gemini-3.1-flash-lite-medium-c5-full-tavily`
- 전체 RACE 점수: `0.4545`

아래 분류는 주제 분류가 아니다. 답변 생성 과정에서 무엇이 잘못됐는지를 나눈 실패 모드 분류다.

## 1. 포괄적 항목 Coverage 손실

### 증상

프롬프트가 많은 구체 항목을 빠짐없이 요구하는데, 최종 답변은 이를 정교한 보고서식 요약으로 압축한다.

자주 나타나는 형태:

- 상위 기업 목록
- 대표 제품 목록
- 플러그인별 기능 지원표
- 캐릭터/세력/능력 taxonomy
- 연구그룹 목록
- 하드웨어 모델 목록

### 대표 케이스

- `91`: Saint Seiya의 갑옷 class, 세력, 캐릭터, power, technique, arc, fate.
- `66`: Notion의 table, kanban, calendar, list view를 대체할 수 있는 Obsidian plugin.
- `83`: tablet-style payment/SaaS hardware의 제조사, 모델, 구성, 가격, 설치대수, 지역.
- `2`: 글로벌 보험사 top 10과 여러 비교 축.
- `6`: embodied intelligence의 기술 route와 대표 회사.
- `15`: quantum network 연구그룹과 top 10 비교.

### 추정 원인

더 깊은 문제는 row-count validator가 없다는 것이 아니다. 시스템이 이 작업을 artifact 구성 문제가 아니라 문서 생성 문제로 처리한다.

기대되는 workflow:

1. 필요한 entity universe를 정의한다.
2. 후보군을 수집한다.
3. entity를 선별하거나 ranking한다.
4. 구조화된 evidence ledger를 채운다.
5. 빠진 cell을 찾는다.
6. gap-driven follow-up search를 수행한다.
7. 채워진 artifact를 prose와 table로 렌더링한다.

현재 동작은 더 이런 쪽에 가깝다:

1. 주제를 조사한다.
2. landscape를 요약한다.
3. 그럴듯한 보고서를 작성한다.

이 과정에서 entity-by-entity coverage가 사라진다.

### 검색 품질 관점

이 유형은 검색 결과가 관련 있어도 실패할 수 있다. 문제는 검색이 missing artifact cell을 채우는 방향으로 돌지 않는다는 점이다.

검색 루프는 이런 질문을 기준으로 돌아야 한다:

- 아직 빠진 필수 entity는 무엇인가?
- 아직 비어 있는 필수 column은 무엇인가?
- 대표 예시가 없는 category는 무엇인가?
- 이 cell을 뒷받침하는 source는 무엇인가?

### 개선 방향

artifact-first research state를 도입한다.

- `deliverable_contract`: 사용자가 실제로 받고 싶어 한 산출물.
- `evidence_ledger`: row, column, source, confidence, missing reason.
- `gap_list`: targeted follow-up search가 필요한 cell.
- `section_writer`: 구조화된 evidence를 바탕으로 한 section만 렌더링.

section writer 설계는 좋지만, structured section spec과 evidence를 같이 넘겨야 의미가 있다. 그렇지 않으면 section writer도 작은 보고서만 쓰게 된다.

## 2. 명시적 Schema 보존 실패

### 증상

사용자가 명시적인 output structure를 줬는데, 최종 답변에서 그 구조가 narrative 안으로 흐려진다.

대표 signal:

- `top 10`
- `3-5개 방향`
- `2-3개 회사`
- `9계층`
- `2020-2050`
- `각 회사별 A/B/C/D 비교`

### 대표 케이스

- `12`: 물 기업 기술혁신 top 10, 경제효과, 중국 비교, 3-5개 미래 방향.
- `2`: 보험사 top 10과 미래 자산순위 top 2-3 후보.
- `1`: 중국 9계층과 중산층 특징, 규모, 재력.
- `51`: 일본 고령자 2020-2050 인구와 산업별 소비 잠재력.
- `15`: quantum network 연구그룹, publication venue, leader, funding, project, top 10.

### 추정 원인

명시 구조는 실제 user intent이며 deliverable contract의 일부로 취급해야 한다. 다만 나쁜 해결책은 마지막에 얕은 row-count gate만 붙이는 것이다. 그것은 너무 국소적이고 너무 늦다.

더 큰 문제는 explicit structure가 전체 research lifecycle을 관통하지 않는다는 점이다. 이 구조는 다음 단계 전체에 영향을 줘야 한다:

- planning,
- search query,
- evidence storage,
- section spec,
- writing,
- final assembly.

### 검색 품질 관점

검색도 schema-aware여야 한다. 사용자가 `top 10 companies x 6 dimensions`를 요구했는데 industry overview page만 보면 부족하다.

좋은 source:

- annual report,
- investor presentation,
- official statistics,
- filing,
- ranking dataset,
- market report,
- product docs,
- primary institutional page.

약한 source:

- generic trend blog,
- one-off news article,
- unsourced summary,
- SEO comparison page.

### 개선 방향

`deliverable_contract`를 final-output validator가 아니라 research object로 사용한다.

명시 구조마다:

- 필요한 section/table을 만들고,
- 어떤 부분이 충족됐는지 추적하고,
- 빠졌거나 비교 불가능한 data를 설명하고,
- 최종 답변에서 구조가 보이게 유지한다.

강제로 완전한 척하면 hallucination 위험이 커진다. 대신 missingness를 명시한다.

- `not publicly disclosed`
- `no comparable public data found`
- `proxy used`
- `source conflict`

## 3. 사용자 Category 재해석

### 증상

모델이 사용자의 category system을 유지하지 않고, 자기식의 더 추상적인 framework로 바꾼다.

답변은 더 똑똑해 보일 수 있지만, 사용자가 물어본 좌표계에서 멀어진다.

### 대표 케이스

- `39`: 사용자는 게임 타입별 user profile을 원했지만, AIQ는 추상적인 player archetype으로 재구성했다.
- `91`: 사용자는 Saint Seiya의 갑옷 class, 캐릭터, power, technique, arc, fate를 원했지만, AIQ는 canon scope와 methodology로 시작했다.
- `66`: 사용자는 Notion view type을 대체할 Obsidian plugin을 원했지만, AIQ는 architecture와 query engine을 강조했다.
- `70`: 사용자는 Servlet에서 Spring Boot까지의 evolution을 원했지만, AIQ는 JSP, Struts, Spring MVC 같은 중간 세대를 압축했다.

### 추정 원인

LLM은 synthesis와 abstraction으로 자연스럽게 수렴한다. 이것은 insight에는 도움이 되지만, 사용자의 category가 task structure 자체일 때는 해롭다.

사용자 category는 장식적 목차가 아니다. 많은 경우 사용자의 mental model이다.

- 게임 설계자에게는 genre가 분석 좌표계다.
- Obsidian 사용자는 view별 기능 충족 여부를 보고 싶다.
- software history 질문에서는 framework 세대가 중요하다.
- fandom taxonomy에서는 faction과 class가 coverage 기준이다.

### 검색 품질 관점

검색이 사용자 category가 아니라 모델의 추상 framework를 따라갈 수 있다. 그러면 고수준 source는 얻지만 category coverage가 약해진다.

예:

- 나쁨: generic player motivation theory만 검색.
- 좋음: RPG user, FPS user, MOBA user, casual game user, strategy game user를 각각 검색한 뒤 category 안에서 motivation을 종합.

### 개선 방향

category preservation by default.

1. 사용자 category를 primary coordinate system으로 둔다.
2. 모델의 분석 framework는 secondary layer로 추가한다.
3. category를 바꿀 경우 mapping rationale을 명시한다.
4. 새 framework를 추가할 때 mapping table을 둔다.

규칙:

사용자 category first. AIQ framework second.

## 4. 실무 Detail 부족

### 증상

답변이 개념은 설명하지만, 설계/구현/운영/제조/검증에 쓸 수 있는 수준까지 내려가지 못한다.

자주 빠지는 detail:

- procedure,
- configuration,
- process chain,
- validation metric,
- failure mode,
- quality control,
- tradeoff,
- rollout plan,
- experiment design.

### 대표 케이스

- `65`: modern control theory를 적용한 농업 3D reconstruction과 phenotyping.
- `68`: Kubernetes node count 동적 조정.
- `70`: Servlet에서 Spring Boot까지의 engineering evolution.
- `86`: NEV hollow motor shaft 제조 기술.

### 검색 품질 판단

이 유형은 원인이 섞여 있다.

`65`:

- 검색 품질: 중상.
- PMC, ScienceDirect, MDPI, Springer, IEEE, Frontiers 등이 나왔다.
- 관련 재료는 있었지만 calibration, validation, experiment, metric을 포함한 구체적 design report로 변환하지 못했다.

`68`:

- 검색 품질: 중간.
- KEDA, Datadog, Learnkube, StackOverflow, vendor blog 등 관련 결과는 있었다.
- 다만 primary source 비중이 약했다. Kubernetes, Karpenter, Prometheus Adapter, KEDA, cloud-provider docs를 더 우선해야 했다.

`70`:

- 검색 품질: 낮음.
- LinkedIn, Medium, GeeksForGeeks, BMC blog, StackOverflow 비중이 높고 Spring official docs는 일부였다.
- 깊은 framework evolution 답변을 만들기에는 source quality가 약했다.

`86`:

- 검색 품질: 중상.
- ScienceDirect, Springer, SAE, ASME, MDPI, IEEE 등이 나왔다.
- 유용한 자료는 있었지만 NDT, tolerance, yield, cost tradeoff 같은 operational process-chain detail을 충분히 추출하지 못했다.

### 추정 원인

시스템은 topic-relevant material을 가져온 뒤 conceptual report를 쓴다. evidence를 practical artifact로 변환하는 과정이 약하다.

practical-detail task에서는 검색과 작성 모두 use-case lens가 필요하다.

- operator가 쓸 수 있는가?
- engineer가 구현할 수 있는가?
- researcher가 실험을 재현할 수 있는가?
- manufacturer가 공정 옵션을 비교할 수 있는가?

### 개선 방향

task-depth routing을 추가한다.

- design blueprint,
- implementation guide,
- operations runbook,
- validation plan,
- process-chain analysis,
- migration guide.

각 route에 필요한 artifact component를 명시한다.

- component,
- workflow,
- decision point,
- configuration 또는 parameter,
- metric,
- failure mode,
- validation,
- rollout 또는 experiment plan.

## 5. Corpus와 Case Study 폭 부족

### 증상

프롬프트가 작품, 학자, 강의, 사례, 연구 corpus를 넓게 요구하는데, AIQ는 theory와 context는 제공하지만 case base가 좁다.

### 대표 케이스

- `79`: MENA films with transgender themes.
- `29`: 1950년대 이후 중국 고대문학 연구자.
- `23`: 전국 1등 교육혁신/청년교사 경진대회 강의.
- `32`: 1937-1949 중국 역사학 연구.
- `71`: 글로벌 K-12 education case와 현장 교사 관점.

### 추정 원인

시스템이 corpus discovery 전에 conceptual research를 먼저 한다.

나쁜 workflow:

1. broad theory를 검색한다.
2. context를 작성한다.
3. 몇 개 case를 언급한다.

필요한 workflow:

1. candidate corpus를 찾는다.
2. inclusion/exclusion 기준을 정한다.
3. case를 cluster 또는 ranking한다.
4. 대표 case를 선정한다.
5. case-by-case 분석을 한다.
6. cross-case pattern을 종합한다.

### 검색 품질 관점

이 유형은 검색 품질에 특히 민감하다.

좋은 검색 대상:

- film festival page,
- academic bibliography,
- course award page,
- official competition result,
- scholar profile,
- institutional CV,
- historiography bibliography,
- classroom case-study report.

약한 검색 대상:

- generic trend summary,
- high-level theory essay,
- encyclopedia page,
- unsourced list.

### 개선 방향

corpus-discovery phase를 추가한다.

- 사용할 case보다 더 많은 candidate를 모은다.
- source와 selection reason을 보존한다.
- 필요하면 제외한 case와 exclusion reason도 남긴다.
- cross-case synthesis 전에 case table을 먼저 작성한다.

paper-style prompt라면 다음 구조가 필요하다:

- corpus map,
- method,
- case-study table,
- deep dive,
- cross-case synthesis.

## 6. 정량 Data Density 부족

### 증상

답변이 시장 규모, 성장률, 가격, penetration, 인구, 재무 strength를 말하지만, 비교 가능한 숫자가 충분하지 않다.

프롬프트는 정량 비교를 요구하는데 output은 정성 설명에 머문다.

### 대표 케이스

- `2`: 글로벌 보험사 growth, dividend, rating, asset, China potential.
- `12`: 물 기업 기술혁신의 economic benefit scale과 commercialization result.
- `51`: 일본 고령자 인구와 2020-2050 산업별 소비 잠재력.
- `61`: 고등어 가격 dynamics의 시장별/시계열 자료.
- `83`: POS hardware price range, installed base, regional penetration.
- `1`: 중국 계층별 income, wealth, population scale.

### 추정 원인

시스템이 data-bearing source보다 trend와 summary를 찾는다. 숫자가 검색 결과에 있어도 최종 synthesis에서 정성 표현으로 바뀐다.

약한 output 예:

- `strong growth`
- `large potential`
- `increasing penetration`
- `significant volatility`
- `large middle class`

기대 output에는 다음이 필요하다:

- percentage,
- count,
- currency,
- CAGR,
- time range,
- source date,
- unit,
- comparable metric.

### 검색 품질 관점

좋은 source:

- annual report,
- investor presentation,
- official statistics,
- government dataset,
- OECD, UN, World Bank, FAO,
- industry dataset,
- exchange filing,
- price time series,
- market-size forecast PDF.

약한 source:

- generic consulting summary,
- SEO trend blog,
- PR article,
- isolated number만 있는 news article,
- unsourced aggregator page.

### 개선 방향

data-acquisition phase를 추가한다.

1. 필요한 metric을 식별한다.
2. data-bearing source를 검색한다.
3. value, unit, source, date, geography, confidence를 저장한다.
4. 단위를 normalize한다.
5. 비교 불가능한 값을 표시한다.
6. narrative보다 table을 먼저 렌더링한다.

불확실한 data는 삭제하지 말고 명시한다.

- `not disclosed`
- `proxy metric`
- `source range`
- `not directly comparable`

## 공통 Architecture 결론

공통 문제는 단순히 답변 길이가 아니다. 더 깊은 문제는 시스템이 deep research를 prose generation으로 처리하는 경향이다.

낮은 점수 케이스에서는 deep research를 artifact construction으로 다뤄야 한다.

1. deliverable contract를 추론한다.
2. structured research state를 만든다.
3. missing evidence를 채우는 방향으로 검색한다.
4. 사용자 category와 명시 schema를 보존한다.
5. evidence에서 section을 렌더링한다.
6. 최종 조립 과정에서 artifact를 압축해 없애지 않는다.

section writer 설계는 좋은 방향이지만, structured evidence와 section spec이 같이 있어야 한다. 그렇지 않으면 section writer도 작은 narrative report를 생성할 뿐이다.
