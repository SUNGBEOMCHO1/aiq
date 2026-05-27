# AIQ Low-Score Case-by-Case Analysis

## Scope

This analysis uses only the AIQ full DeepResearch Bench run:

- AIQ output: `drb-ensemble-gemini-3.1-flash-lite-medium-c5`
- Search backend: Tavily
- Official RACE output: `/tmp/deep_research_bench_official/results/race/aiq-gemini-3.1-flash-lite-medium-c5-full-tavily`
- Overall RACE score: `0.4545`

Claude is not used as the comparator here. Reference answers are used only to infer the expected coverage density and answer shape for each prompt.

## Distribution Check

| Group | n | Overall | Comprehensiveness | Insight | Instruction Following | Readability |
|---|---:|---:|---:|---:|---:|---:|
| Bottom 20 | 20 | 0.4163 | 0.3811 | 0.4269 | 0.4115 | 0.4656 |
| Middle 20 | 20 | 0.4564 | 0.4335 | 0.4530 | 0.4734 | 0.4865 |
| Top 20 | 20 | 0.4858 | 0.4626 | 0.4840 | 0.5021 | 0.5075 |

Main read:

- The largest bottom-vs-top gaps are `Comprehensiveness` and `Instruction Following`.
- Readability is lower too, but it is not the primary failure mode.
- The bottom cases are mostly exhaustive inventory, taxonomy, ranking, or multi-dimensional comparison prompts.
- The low cases generally did not fail because tools crashed. For the bottom 10, workflow logs contained `LLM_END` and `TOOL_END` events with no explicit tool/LLM exceptions. Most of them used dozens of Tavily calls. The failure is in final answer selection, compression, and schema alignment.

## Bottom 10 Cases

| ID | Score | Weakest Axis | AIQ/Reference Size | Prompt Shape | Case-by-Case Diagnosis |
|---:|---:|---|---:|---|---|
| 91 | 0.3502 | Comprehensiveness | 12% | Saint Seiya taxonomy and character coverage | AIQ gives a polished canon/methodology report, but the task needs exhaustive faction/category coverage: armor classes, characters, power, techniques, arcs, and fates. It covers major classes such as Bronze/Silver/Gold/Marina/Specter, but misses expected breadth such as God Warriors and many character-level rows. The answer should be category-first, not methodology-first. |
| 79 | 0.3538 | Insight | 33% | MENA transgender film paper | AIQ has theory and context, but the concrete film corpus appears too narrow. It includes trans theory anchors such as Butler, but misses expected film/theory breadth such as wider MENA film mapping and some major reference points. The paper needs an annotated filmography plus several deep case studies, not only a compact theory-led essay. |
| 12 | 0.3898 | Comprehensiveness | 17% | Water-utility innovation top 10 | The prompt asks for top 10 commercialized innovations ranked by economic benefit, company names, technologies, industrial applications, China comparison, and 3-5 future technical directions. AIQ's answer is far too short for that many required fields and does not visibly preserve the requested ranking/recommendation structure. |
| 66 | 0.4013 | Comprehensiveness | 19% | Obsidian plugins replicating Notion views | AIQ discusses plugin landscape and architecture, but the prompt needs a plugin-by-plugin view matrix for Table, Kanban, Calendar, and List. Missing or weakly covered contenders such as DB Folder reduce visible coverage. The answer should start with a support matrix and only then explain architecture. |
| 2 | 0.4076 | Comprehensiveness | 19% | Top 10 global insurers | The task requires 10 companies across financing, credibility, 5-year growth, dividends, China potential, and future top 2-3 asset-rank candidates. AIQ compresses too many dimensions into a short report, so several requested columns are under-evidenced. This should be a dense ranked table plus a final 2-3 company recommendation. |
| 83 | 0.4147 | Comprehensiveness | 16% | Tablet-style payment/SaaS hardware | AIQ frames the smart POS ecosystem well, but the prompt asks for manufacturers, models, configurations, images, use cases, penetration, price ranges, installed base, and regions. Images are absent and device-model inventory is not deep enough. This is an inventory task and should be model-first. |
| 65 | 0.4181 | Comprehensiveness | 18% | Agricultural engineering design report | AIQ gives an abstract control-theoretic framework, but the expected design report needs concrete system design: hardware, acquisition pipeline, reconstruction algorithms, phenotyping outputs, control loops, validation metrics, and experiments. The weakest point is practical design and validation detail. |
| 70 | 0.4190 | Comprehensiveness | 19% | Java Servlet to Spring Boot evolution | AIQ covers the high-level evolution but omits important intermediate stages and repeated fields. The reference shape expects a chronological framework-by-framework comparison: core functionality, problems solved, limitations, and how the next generation addressed them. Missing depth around JSP/Struts/Spring MVC hurts instruction coverage. |
| 39 | 0.4193 | Instruction Following | 12% | Game user personas by game type | AIQ reframes the answer into abstract player archetypes such as hardcore competitive, immersive narrative, social creation, and optimization. The prompt asks for user personas by game type. It should cover genres such as RPG, FPS/TPS, MOBA, casual, strategy, simulation, etc., with demographics, motivations, spend, retention, and design implications. |
| 6 | 0.4214 | Insight | 16% | Global embodied intelligence landscape | AIQ gives a broad market landscape, but the prompt asks for technical routes and representative companies with technology path, product progress, commercialization, funding, and team. The answer needs route-by-route and company-by-company rows. The current synthesis is too compressed to support a strong comparison. |

## Extended Bottom 20 Notes

| ID | Score | Likely Root Cause |
|---:|---:|---|
| 15 | 0.4219 | Quantum network prompt requires top research groups, publication venues, leader backgrounds, funding, projects, and a top-10 ranking. AIQ is too short for group-level comparison. |
| 51 | 0.4263 | Japan elderly consumption prompt requires 2020-2050 demographic trajectory and industry-by-industry consumption potential. AIQ likely lacks enough quantified sector detail. |
| 1 | 0.4319 | China income/class prompt needs actual income and financial status by class plus middle-class size/wealth. AIQ is a compact social analysis, not a dense class-by-class table. |
| 29 | 0.4322 | Ancient Chinese literature scholar prompt needs scholar-by-scholar education, institutions, disciplinary bias, and trends over cohorts. AIQ likely under-enumerates scholars. |
| 23 | 0.4325 | Teaching competition prompt asks for national first-prize course cases and materials. AIQ is too generic and too short for concrete course/case inventory. |
| 86 | 0.4331 | Hollow motor shaft manufacturing prompt needs manufacturing process options, NEV requirements, technical tradeoffs, suppliers, quality control, and market/application detail. AIQ is much smaller than expected. |
| 32 | 0.4359 | Chinese historiography prompt asks for field, perspective, method, theory, and conclusion comparisons for 1937-1949 research. AIQ lacks a detailed comparative matrix. |
| 68 | 0.4368 | K8S dynamic node-count prompt likely needs implementation recipes across autoscaling approaches, metrics, cloud/on-prem constraints, and failure modes. AIQ gives useful but incomplete engineering breadth. |
| 71 | 0.4396 | K-12 education prompt asks for global cases plus frontline teacher perspective. AIQ likely lacks enough case coverage and classroom-level operational detail. |
| 61 | 0.4409 | Chub mackerel price dynamics prompt needs market-by-market price data, time-series drivers, supply/demand shocks, and regional comparison. AIQ is not data-dense enough. |

## Cross-Case Pattern

The common failure pattern is not "bad prose" or "too much supplemental information." It is:

1. AIQ starts with an analytical report template.
2. The prompt actually requires an exhaustive artifact: ranking, taxonomy, inventory, timeline, or comparison matrix.
3. AIQ compresses the concrete rows and fields into a narrative summary.
4. RACE then penalizes both comprehensiveness and instruction following.

The report template works better on broad research and trend prompts, where methodology and synthesis are part of the requested deliverable. It underperforms when the evaluator expects visible coverage of many requested entities.

## Improvement Targets

1. Add a prompt-clause checklist before final synthesis.
   - Extract requested entities, dimensions, counts, time range, geography, format, and recommendation clauses.
   - Require every clause to map to a visible heading, table column, or list.

2. Route exhaustive prompts to an entity-first skeleton.
   - Rankings: one row per ranked item, all requested columns.
   - Taxonomies: one section per category, one row per entity.
   - Plugin/device/company inventories: support matrix first, explanation second.
   - Timelines: one row per era/framework/generation with repeated comparison fields.

3. Use explicit unknown placeholders instead of dropping fields.
   - If a requested field cannot be found, write `unknown/not publicly disclosed` with a citation note.
   - This preserves instruction following even when evidence is incomplete.

4. Add a final coverage gate.
   - Count requested entities vs returned entities.
   - Count requested dimensions vs table columns/sections.
   - Flag answers where final output is less than roughly 25-30% of expected artifact density for inventory-style prompts.

5. Rerun a focused validation subset after changes.
   - Bottom 10 cases above.
   - 5 high-scoring controls, such as IDs 20, 14, 56, 16, and 96.
   - Success criterion: bottom-case `Comprehensiveness` and `Instruction Following` improve without degrading high-scoring research prompts.
