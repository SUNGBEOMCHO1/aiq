# AIQ Low-Score Failure Categories

## Scope

This file summarizes the six recurring failure categories observed in the AIQ-only DeepResearch Bench RACE analysis.

Baseline:

- Run: `drb-ensemble-gemini-3.1-flash-lite-medium-c5`
- Search backend: Tavily
- Official RACE result: `/tmp/deep_research_bench_official/results/race/aiq-gemini-3.1-flash-lite-medium-c5-full-tavily`
- Overall RACE score: `0.4545`

The categories below are not topic labels. They are failure-mode labels: what went wrong in the research and answer-production process.

## 1. Exhaustive Inventory Coverage Loss

### Symptom

The prompt asks for many concrete entities, but the final answer collapses them into a polished report.

Common forms:

- top companies
- representative products
- plugin feature support
- character/faction/ability taxonomy
- research groups
- hardware models

### Representative Cases

- `91`: Saint Seiya armor classes, factions, characters, powers, techniques, arcs, and fates.
- `66`: Obsidian plugins replicating Notion table, kanban, calendar, and list views.
- `83`: Tablet-style payment/SaaS hardware manufacturers, models, configurations, prices, installed base, and regions.
- `2`: Top 10 global insurers with multiple comparison dimensions.
- `6`: Embodied intelligence routes and representative companies.
- `15`: Quantum network research groups and top-10 comparison.

### Likely Root Cause

The deeper issue is not a missing row-count validator. The system treats the task as document generation instead of artifact construction.

The expected workflow should be:

1. Define the universe of required entities.
2. Collect candidates.
3. Select or rank entities.
4. Fill a structured evidence ledger.
5. Identify missing cells.
6. Run gap-driven follow-up research.
7. Render the artifact into prose and tables.

Current behavior is closer to:

1. Research the topic.
2. Summarize the landscape.
3. Write a good-looking report.

That loses entity-by-entity coverage.

### Search-Quality Angle

This category can fail even when search finds relevant material. The problem is often that search is not driven by missing artifact cells.

The search loop should ask:

- Which required entity is still missing?
- Which required column is still empty?
- Which category has no representative examples?
- Which source supports this specific cell?

### Fix Direction

Introduce artifact-first research state:

- `deliverable_contract`: what the user asked to receive.
- `evidence_ledger`: rows, columns, sources, confidence, missing reasons.
- `gap_list`: cells that need targeted follow-up search.
- `section_writer`: renders one section from structured evidence, without inventing a new structure.

The section writer idea is useful, but only if it receives structured section specs and evidence. Otherwise it just writes smaller reports.

## 2. Explicit Schema Preservation Failure

### Symptom

The user gives an explicit output structure, but the final answer softens it into narrative.

Common signals:

- `top 10`
- `3-5 directions`
- `2-3 companies`
- `9 classes`
- `2020-2050`
- `compare each company by A/B/C/D`

### Representative Cases

- `12`: Water-utility innovation top 10, economic benefits, China comparison, and 3-5 future directions.
- `2`: Top 10 insurers plus future top 2-3 asset-rank candidates.
- `1`: China's nine income/social classes plus middle-class characteristics, size, and wealth.
- `51`: Japan elderly population from 2020 to 2050 plus industry consumption potential.
- `15`: Quantum network research groups, publication venues, leaders, funding, projects, and top 10.

### Likely Root Cause

The explicit schema is real user intent and should be treated as part of the deliverable contract. The poor fix is to add a shallow final row-count gate. That is too local and too late.

The broader issue is that explicit structure is not carried through the full research lifecycle. It should influence:

- planning,
- search queries,
- evidence storage,
- section specs,
- writing,
- final assembly.

### Search-Quality Angle

Search should be schema-aware. If the prompt asks for `top 10 companies x 6 dimensions`, search cannot stop at industry overview pages.

Good sources include:

- annual reports,
- investor presentations,
- official statistics,
- filings,
- ranking datasets,
- market reports,
- product docs,
- primary institutional pages.

Weak sources include:

- generic trend blogs,
- one-off news articles,
- unsourced summaries,
- SEO comparison pages.

### Fix Direction

Use `deliverable_contract` as a research object, not a final-output validator.

For each explicit structure:

- create expected sections or tables,
- track which parts are satisfied,
- explain any missing or non-comparable data,
- keep the structure visible in final rendering.

Do not force hallucinated completeness. Use explicit missingness:

- `not publicly disclosed`
- `no comparable public data found`
- `proxy used`
- `source conflict`

## 3. User Category Reinterpretation

### Symptom

The model replaces the user's category system with its own more abstract framework.

The answer may look smarter, but it moves away from the user's coordinate system.

### Representative Cases

- `39`: User asks for user profiles by game type. AIQ rewrites this into abstract player archetypes.
- `91`: User asks for Saint Seiya armor classes, characters, powers, techniques, arcs, and fates. AIQ starts with canon scope and methodology.
- `66`: User asks which Obsidian plugins replicate Notion view types. AIQ emphasizes architecture and query engines.
- `70`: User asks for evolution from Servlets to Spring Boot. AIQ compresses intermediate generations such as JSP, Struts, and Spring MVC.

### Likely Root Cause

LLMs tend to synthesize and abstract. That is useful for insight, but harmful when the user's categories are the primary task structure.

The user category is often not cosmetic. It encodes the user's mental model:

- game genres for game design,
- plugin views for tool selection,
- framework generations for software history,
- factions and classes for fandom taxonomy.

### Search-Quality Angle

Search may follow the model's abstract framework instead of the user's categories. That creates high-level sources but weak category coverage.

Example:

- Bad: search for generic player motivation theory only.
- Better: search for RPG users, FPS users, MOBA users, casual game users, strategy game users, and then synthesize motivations inside each category.

### Fix Direction

Use category preservation by default:

1. Treat user categories as the primary coordinate system.
2. Add the model's analytical framework as a secondary layer.
3. If categories are changed, explicitly justify the mapping.
4. Include a mapping table when adding a new framework.

Rule:

User category first. AIQ framework second.

## 4. Practical Detail Insufficiency

### Symptom

The answer explains concepts but does not reach the level needed for design, implementation, operation, manufacturing, or validation.

Missing details often include:

- procedure,
- configuration,
- process chain,
- validation metric,
- failure mode,
- quality control,
- tradeoff,
- rollout plan,
- experiment design.

### Representative Cases

- `65`: Agricultural 3D reconstruction and phenotyping with modern control theory.
- `68`: Dynamic Kubernetes node-count adjustment.
- `70`: Engineering evolution from Servlets to Spring Boot.
- `86`: Hollow motor shaft manufacturing for NEVs.

### Search-Quality Finding

This category has mixed causes.

`65`:

- Search quality: medium-high.
- Sources included PMC, ScienceDirect, MDPI, Springer, IEEE, Frontiers.
- Relevant material existed, but it was not converted into a concrete design report with calibration, validation, experiments, and metrics.

`68`:

- Search quality: medium.
- Relevant results existed, including KEDA, Datadog, Learnkube, StackOverflow, vendor blogs.
- Primary source coverage was weaker than ideal. Kubernetes, Karpenter, Prometheus Adapter, KEDA, and cloud-provider docs should have been prioritized.

`70`:

- Search quality: low.
- Results were heavy on LinkedIn, Medium, GeeksForGeeks, BMC blog, StackOverflow, and only some Spring official docs.
- This is not strong enough for a deep framework-evolution answer.

`86`:

- Search quality: medium-high.
- Sources included ScienceDirect, Springer, SAE, ASME, MDPI, IEEE.
- Useful materials existed, but operational process-chain detail such as NDT, tolerance, yield, and cost tradeoff was not fully extracted.

### Likely Root Cause

The system retrieves topic-relevant material, then writes a conceptual report. It does not reliably transform evidence into a practical artifact.

For practical-detail tasks, search and writing need a use-case lens:

- Can an operator use this?
- Can an engineer implement this?
- Can a researcher run the experiment?
- Can a manufacturer compare process options?

### Fix Direction

Add task-depth routing:

- design blueprint,
- implementation guide,
- operations runbook,
- validation plan,
- process-chain analysis,
- migration guide.

For each route, require the relevant artifact components:

- components,
- workflow,
- decision points,
- configuration or parameters,
- metrics,
- failure modes,
- validation,
- rollout or experiment plan.

## 5. Corpus and Case-Study Breadth Insufficiency

### Symptom

The prompt needs a broad corpus of works, scholars, courses, cases, or studies. AIQ gives theory and context, but the case base is too narrow.

### Representative Cases

- `79`: MENA films with transgender themes.
- `29`: Mainland Chinese ancient-literature scholars since the 1950s.
- `23`: National first-prize teaching innovation or young-teacher competition courses.
- `32`: Chinese historiography on 1937-1949.
- `71`: Global K-12 education cases and frontline teacher perspective.

### Likely Root Cause

The system performs conceptual research before corpus discovery.

Bad workflow:

1. Search broad theory.
2. Write context.
3. Mention a few cases.

Needed workflow:

1. Discover candidate corpus.
2. Define inclusion/exclusion criteria.
3. Cluster or rank cases.
4. Select representative cases.
5. Analyze case-by-case.
6. Synthesize cross-case patterns.

### Search-Quality Angle

This category is highly search-sensitive.

Good search targets:

- film festival pages,
- academic bibliographies,
- course award pages,
- official competition results,
- scholar profiles,
- institutional CVs,
- historiography bibliographies,
- classroom case-study reports.

Weak search targets:

- generic trend summaries,
- high-level theory essays,
- encyclopedia pages,
- unsourced lists.

### Fix Direction

Add a corpus-discovery phase:

- gather more candidates than will be used,
- keep source and selection reason,
- preserve excluded cases with exclusion reasons when useful,
- write case tables before cross-case synthesis.

For paper-style prompts, include:

- corpus map,
- method,
- case-study table,
- deep dives,
- cross-case synthesis.

## 6. Quant and Data Density Insufficiency

### Symptom

The answer talks about market size, growth, price, penetration, population, or financial strength, but lacks enough comparable numbers.

The output becomes qualitative where the prompt needs quantitative comparison.

### Representative Cases

- `2`: Global insurers: growth, dividends, ratings, assets, China potential.
- `12`: Water-utility innovation: economic benefit scale and commercialization results.
- `51`: Japan elderly population and industry consumption potential from 2020 to 2050.
- `61`: Chub mackerel price dynamics by market and time.
- `83`: POS hardware price ranges, installed base, and regional penetration.
- `1`: Chinese class income, wealth, and population scale.

### Likely Root Cause

The system searches for trends and summaries, not data-bearing sources. Even when numbers appear, final synthesis often turns them into qualitative claims.

Examples of weak output:

- `strong growth`
- `large potential`
- `increasing penetration`
- `significant volatility`
- `large middle class`

The expected output needs:

- percentages,
- counts,
- currency,
- CAGR,
- time ranges,
- source dates,
- units,
- comparable metrics.

### Search-Quality Angle

Good sources:

- annual reports,
- investor presentations,
- official statistics,
- government datasets,
- OECD, UN, World Bank, FAO,
- industry datasets,
- exchange filings,
- price time series,
- market-size forecast PDFs.

Weak sources:

- generic consulting summaries,
- SEO trend blogs,
- PR articles,
- news articles with isolated numbers,
- unsourced aggregator pages.

### Fix Direction

Add a data-acquisition phase:

1. Identify required metrics.
2. Search for data-bearing sources.
3. Store value, unit, source, date, geography, and confidence.
4. Normalize units.
5. Flag non-comparable values.
6. Render tables before narrative.

Use explicit uncertainty instead of deleting weak data:

- `not disclosed`
- `proxy metric`
- `source range`
- `not directly comparable`

## Cross-Cutting Architectural Takeaway

The common issue is not simply answer length. The deeper issue is that the system often treats deep research as prose generation.

For these low-score cases, the system should treat deep research as artifact construction:

1. infer the deliverable contract,
2. build structured research state,
3. search to fill missing evidence,
4. preserve user categories and required schema,
5. render sections from evidence,
6. assemble without compressing away the artifact.

The section-writer design is a good direction only when paired with structured evidence and section specs. Without those, section writers will still produce smaller narrative reports.
