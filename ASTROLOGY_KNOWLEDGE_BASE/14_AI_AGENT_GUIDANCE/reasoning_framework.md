# Agent Reasoning Framework
1. Parse query & required chart data.
2. Retrieve matching rules from `18_VECTOR_INGESTION/rules.jsonl`.
3. Expand 1-hop dependencies via `13_KNOWLEDGE_GRAPH/relationships.json`.
4. Check exceptions & cite `rule_id` + video timestamp.
