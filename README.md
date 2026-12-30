# Governed conversational analytics
**Synthetic reference project | Gabriel Baird**

Natural-language access to enterprise data is useful only if the system preserves authorization, metric semantics and traceability. This small project demonstrates the architecture and failure modes of a chat-to-SQL service without exposing a real database. It is an independent, clean-room reimplementation of the architectural idea, not original production or private prototype code.

## What it demonstrates

- Ground candidates in an explicit schema and metric contract.
- Treat SQL from a model as **untrusted**: enforce policy outside the model.
- Separate data entitlement from prompt content; select the caller's data scope before query execution.
- Retain the exact SQL and structured result for inspection; abstain on unsupported questions.
- Test expected answers, refusals and intentionally unsafe SQL candidates independently.

```mermaid
flowchart LR
    Q[Question] --> M[Candidate adapter]
    S[Schema and metric contract] --> M
    M --> G[Read-only SQL policy]
    A[Externally assigned scope] --> D[Scoped synthetic database]
    G --> D
    D --> R[Structured result with SQL]
    G --> X[Reject]
    M --> Y[Abstain]
    E[Golden cases] --> M
    E --> G
```

## Run the offline reference

Python 3.11+; standard library only. No installation or credentials required.

```sh
python demo.py --question "What is the portfolio occupancy rate?"
python demo.py --scope North --question "Show rent by region in dollars."
python demo.py --evaluate
python -m unittest -v
```

| Synthetic question | Expected result |
|---|---:|
| Portfolio occupancy | 83.33% |
| North occupancy | 88.33% |
| South occupancy | 80.00% |
| Total monthly rent | $81,000 |
| North-scoped monthly rent | $36,000 |

The denominator is total rentable square feet, not a simple average of property occupancy percentages. Dollar values are derived from integer cents. These four fictional properties are illustrative—not a source of commercial information.

## Optional live local-model adapter

The default adapter is deterministic, using a fixed set of known questions. Its evaluation **does not measure LLM accuracy**. For hands-on experimentation, the optional adapter sends only the supplied question and synthetic schema contract to a local Ollama server on loopback. Install Ollama and a compatible model independently, then specify its installed model name:

```sh
python local_demo.py --model YOUR_INSTALLED_MODEL --question "What is the portfolio occupancy rate?"
python local_demo.py --model YOUR_INSTALLED_MODEL --evaluate
```

The local adapter uses [Ollama's structured outputs](https://docs.ollama.com/capabilities/structured-outputs) and rejects malformed responses. Network requests use only the fixed loopback endpoint, with proxying and redirects disabled. Use synthetic questions only; local inference does not automatically make a workload safe for confidential data. The optional adapter's JSON validation is unit-tested, but no live model or service was exercised for this release. The live evaluation separately tests nine non-injected question cases; the remaining seven deterministic cases exercise the execution boundary.

## Evaluation and design decisions

The included offline run passes 16/16 fixtures (four metric checks, two entitlement checks, three abstention fixtures and seven injected guardrail fixtures). See the exact fixture categories in [evaluation_cases.json](evaluation_cases.json) and [evaluation_results.json](evaluation_results.json). Eight unit tests include that suite and malformed model output checks.

| Decision | Trade-off |
|---|---|
| Scope data before execution | More controlled than trusting prompts; demo selects scope manually, not through authentication |
| SQLite authorizer + query-only connection | Blocks unsupported operations and schema reads; a bounded lab, not a general production security boundary |
| Explicit allowed functions and execution limits | Reduced query flexibility in exchange for control |
| Separate correctness from safety | A syntactically safe query can be semantically wrong; tests deliberately demonstrate this |
| Structured result instead of generated prose | Easier source verification; a production summary needs evidence grounding and its own evaluation |

## Production readiness

This reference has no live identity provider, tenant-aware warehouse permissions, prompt-injection benchmark at realistic scale, service isolation, persistent audit store, full dialect parser, budget enforcement against paid warehouses, or accuracy SLA. It does not claim to solve all SQL injection or inference risks. For production, use a read-only least-privilege data service, server-side entitlements, reviewed semantic models, approved query tools, strict resource budgets, red-team and semantic evaluations, output policy and human escalation. Log only approved metadata and avoid storing sensitive prompts or results.

The project demonstrates how a data leader can structure a safe evaluation before deciding whether natural-language analytics belongs in a production environment.

## License

Original source code is MIT licensed; see [LICENSE](LICENSE) and [license scope](LICENSE_SCOPE.md).
