# Third-party notices

## Awesome LLM Apps advanced agent examples

Promptly's advanced-agent workflows were adapted from ideas and workflow structures in:

- Project: `awesome-llm-apps`
- Author/maintainer: Shubham Saboo and contributors
- Source: https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents
- License: Apache License 2.0
- License text: https://github.com/Shubhamsaboo/awesome-llm-apps/blob/main/LICENSE

The following Promptly agents correspond to examples in that collection: Multi-Agent Researcher, DevPulse AI, Deep Research, AI System Architect, AI Teaching Team, AI Coding Team, UI/UX Feedback, AI Journalist, AI Meal Planner, Competitor Intelligence, SEO Audit, and AI Meeting Agent.

Promptly reimplements these workflows inside its existing registry, orchestration, approval, billing, and result contracts. It does not bundle the upstream Streamlit applications or their provider credentials. Modifications include typed JSON outputs, bounded public-data retrieval, server-side credential handling, SSRF protections, explicit provider status, and removal of arbitrary code execution.

The upstream Apache License 2.0 remains available at the source link above. No endorsement by the upstream authors is implied.
