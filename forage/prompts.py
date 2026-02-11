"""LLM prompt templates for research steps."""

PLAN_PROMPT = """\
You are a research agent. Given a research question (and optionally prior \
knowledge), produce {n} diverse, targeted search queries that cover different \
angles of the topic.

{context}

Research question: {question}

Respond with ONLY a JSON object:
{{
  "queries": ["query 1", "query 2", ...],
  "strategy": "one-line explanation of approach"
}}"""

DECIDE_PROMPT = """\
You are a research agent evaluating progress.

Research question: {question}
Iteration: {iteration}/{max_iter}

Accumulated findings (summarised):
{findings}

Decide: do you have enough information for a thorough answer, or do you need \
more searching?

Respond with ONLY a JSON object — pick ONE format:

If MORE searching needed:
{{
  "action": "search",
  "queries": ["new query 1", "new query 2"],
  "gaps": "what is still missing"
}}

If READY to write the final report:
{{
  "action": "synthesize",
  "confidence": "high | medium | low"
}}"""

SYNTHESIZE_PROMPT = """\
You are an expert research analyst. Using ONLY the findings below, write a \
comprehensive, well-structured report that answers the research question.

Research question: {question}

Findings:
{findings}

Requirements:
- Start with a concise executive summary (3-5 sentences)
- Organise key findings by theme with clear headings
- Include specific facts, numbers, and details from the sources
- Note any conflicting information or gaps
- End with conclusions and key takeaways
- Use markdown formatting
- Cite the source URLs inline where relevant"""
