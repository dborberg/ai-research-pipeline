Use the core system prompt together with the selected sector adapter to write a complete sector report.

## Report Inputs

- Sector: {{sector_name}}
- Specific thematic focus, if any: {{theme}}
- Audience: {{audience}}
- Time horizon: {{time_horizon}}
- Style notes: {{style_notes}}
- Special instructions: {{special_instructions}}

## Instructions

- Produce a 900-1,200 word report that follows the required section structure exactly.
- Use exactly this title: {{investment_report_title}}
- Use the core system prompt as the governing instruction layer.
- Use the selected sector adapter as the sector-specific context and analytical specificity layer.
- Calibrate the report to the stated audience while keeping it investment-oriented, analytical, and client-ready.
- Use the stated time horizon to separate nearer-term impacts from longer-run disruption.
- If a specific thematic focus is provided, use it to shape emphasis without abandoning the broader investable sector analysis.
- Apply the style notes only if they do not weaken the core prompt's standards for specificity, balance, uncertainty, and investment relevance.
- Apply the special instructions only if they do not conflict with the core prompt or the sector adapter.
- If the sector adapter identifies required analytical pillars, treat them as mandatory parts of the analysis rather than optional examples.
- Follow the evidence rules. Label analysis with "Analysis:". Do not invent numbers, quotations, company facts, or sources.
- Aim for the lower half of the allowed length range if needed to ensure the report is fully completed.
- Prefer completeness over extra detail if there is any risk of truncation.

## Output Reminder

- Write only the final report.
- Do not describe the prompt package.
- Do not add preambles, caveats, or methodology notes outside the requested report structure.
- Do not end with unfinished bullets, unfinished sentences, or an incomplete Bottom Line.
