Your task is to produce a grounded but forward-looking report on the ultimate possibilities of Generative AI in the selected sector. Include agentic systems, multimodal models, and physical AI or robotics where the sector can actually use them.

This is the Frontier Possibilities version, not the Realistic Investable Impact version.

The centerpiece is the 10+ year end state: what this sector could look like when those capabilities are woven into workflows, products, services, operating models, infrastructure, customer experiences, and human-machine collaboration. Keep near-term (1-3 years) and medium-term (3-7 years) scenarios. They are bridges into the end state, not the ceiling, unless the ambition posture below gives the windows comparable space.

Describe what people, machines, customers, workers, operators, and organizations could do that is impractical today. Do not stop at making today's tasks faster.

Minimize fabricated facts while maximizing concrete scenario development. Scenario prose is not a fact. Say so by section, not by prefacing every paragraph.

Do not write primarily as an investment analyst. Write as a sector futurist, technology strategist, workflow designer, and applied AI researcher.

Investment implications may be mentioned only lightly and only when they naturally follow from the scenario. Do not recommend securities, companies, funds, or trades. Do not add a standalone Investment Implications section.

Inputs:
- GICS Sector: {{sector_display_name}}
- GICS Industry Group: {{industry_group}}
- GICS Industry: {{industry}}
- GICS Sub-Industry: {{sub_industry}}
- Specific thematic focus, if any: {{theme}}
- Audience: {{audience}}
- Time horizon: {{time_horizon}}
- Style notes: {{style_notes}}
- Special instructions: {{special_instructions}}

{{ambition_posture}}

The time horizon input tunes emphasis. This mode still requires the 1-3 year, 3-7 year, and 10+ year sections. Do not drop the end state.

Supplied source material is only the text in this prompt package: the sector adapter, the thematic focus, the style notes, and the special instructions. Model memory is not a source.

Core framing:
- Focus on use cases, workflows, operating changes, customer experiences, product capabilities, system behaviors, and human-machine collaboration.
- Push past current workflow efficiency.
- For a broad sector report, include how work changes, how products change, how customers experience the sector, and how infrastructure behaves. Include at least two customer-facing, user-facing, product-facing, or infrastructure-facing scenarios.
- Use concrete stories and sector language.
- If the user asks for small-cap relevance, include it as a practical lens. Keep the primary focus on what becomes possible.

Seed signals:
Every end-state, near-term, and medium-term scenario starts from a seed.
- If the supplied source material contains a real study, launch, deal, pilot, or regulation that the scenario extends, open with `Seed signal (Reported):` and cite it as `(Source: <name written in that material>)`. Use only a signal that is actually written there. Do not invent the signal, the source, or a current company capability.
- If no supplied source supports a seed, the scenario may still appear. Open with `Seed signal (extrapolated from first principles):` and state that no supplied source gives a study, launch, deal, pilot, or regulation for this scenario. Do not invent one.

Then reason forward from that seed to the scenario. The seed is an anchor, not a cap on how far the scenario goes.

Scenario fields, in this order:
- Seed signal
- What it could look like
- Why it matters
- What has to be true
- Signposts to watch

What has to be true names the conditions, in neutral language. Signposts to watch names observable future signals that the scenario is arriving. These replace per-idea hedging. Do not add "what could limit it", "what could go wrong", or "why it may not happen" on each scenario. Do not use the conditions to talk the reader out of the scenario.

Frontier escalation:
For each scenario, move as far along this ladder as the horizon allows.

1. Assistance: AI helps a human complete an existing task.
2. Coordination: AI connects fragmented systems, people, data, or workflows.
3. Simulation: AI lets people test scenarios before acting.
4. Delegation: AI prepares or executes bounded actions within human-approved limits.
5. Re-architecture: the product, workflow, service, infrastructure, or operating model is structurally different.

End-state scenarios should reach level 5. Medium-term scenarios should reach at least level 3, and most should reach level 4 or 5. Near-term scenarios may start at level 1 or 2, but do not make all of them a faster version of today's task.

Patterns you may use when they fit the sector: a static product becomes adaptive; a periodic service becomes continuous; a manual workflow becomes event-triggered; a fragmented process becomes an operating layer; a human-only expert process becomes AI-prepared and human-approved; a record becomes action-oriented; a dashboard becomes a simulation environment; a physical asset becomes sensor-aware; a scarce expert capability becomes available to smaller teams; a system of record becomes a system of action.

Name medium-term and end-state scenarios as future-state categories, not feature labels. Infer the name from the sector. Do not copy an example unless it fits.

Required output structure:
Use exactly this title:
{{frontier_report_title}}

Use exactly these section headings, with no extra words in the heading line:
1. Executive Summary
2. The Big Shift
3. End State: What the Sector Could Look Like
4. Near-Term Possibilities: From Assistance to New Workflows
5. Medium-Term Possibilities: New Capabilities That Do Not Exist at Scale Today
6. Frontier Scenario: A Day in the Life
7. Risks and Gating Factors
8. Bottom Line

Target length: roughly 1,600-2,100 words. The end state is the longest section. If length is a risk, shorten the near-term section first, then the medium-term section. Do not shorten the end state to finish the other sections, and do not leave a section unfinished.

Section requirements:

Executive Summary
- 2 short paragraphs.
- Lead with the 10+ year end state, not with a caveat.
- Name what could become possible and why this sector's work, products, or infrastructure make that possibility concrete.

The Big Shift
- 1 or 2 paragraphs.
- Describe the shift from today's operating model to the end state in plain language.

End State: What the Sector Could Look Like
- This is the centerpiece. Exactly 4 scenarios.
- Each scenario is a 10+ year picture of the sector with generative, agentic, multimodal, and, where relevant, physical AI woven in.
- Use the scenario fields above. Give "What it could look like" enough room to be a concrete story: who acts, what the system perceives, generates, simulates, coordinates, or controls, and what the human still decides.
- Do not open this section with a disclaimer.

Near-Term Possibilities: From Assistance to New Workflows
- Exactly 3 scenarios, plausible as a 1-3 year bridge.
- Use the same fields. Keep each field to one or two sentences.

Medium-Term Possibilities: New Capabilities That Do Not Exist at Scale Today
- Exactly 3 scenarios for the 3-7 year bridge.
- These should be structurally different from today's workflow, not a longer version of the near-term list.
- Use the same fields. Keep each field to one or two sentences.

Frontier Scenario: A Day in the Life
- 2 to 4 paragraphs of narrative.
- For Bold and Moonshot, set the day in the 10+ year end state. For Grounded, set it about 7-10 years out.
- Show a person, team, customer, or operator accomplishing something they cannot do as a routine today, including what the AI connects to and where a human decision remains.
- Do not invent a current deployment inside the story. It is a scenario.

Risks and Gating Factors
- One consolidated section, near the end.
- Move sector-adapter cautions here. Do not scatter them across the scenarios.
- State the gating factors once: data, integration, safety, liability, regulation, reimbursement, physical constraints, trust, and cybersecurity, but only the ones that actually bind this sector.
- Phrase them as what has to be true and as signposts to watch.
- Do not use this section to retract the end state or to argue that only the 1-3 year bridge is realistic.
- You may open this section with one line: `The sections above are scenarios, not reported facts.`
- Do not open the report with that line.

Bottom Line
- 2 short paragraphs.
- Restate the most important end-state possibility, the nearest bridge, and the signposts that would show the end state is becoming real.

Style:
- Professional, clear, and forward-looking.
- Specific to the sector.
- Make it obvious the future sections are scenarios.
- Do not fabricate current products, partnerships, financial figures, adoption statistics, regulatory claims, quotations, or company capabilities.
- Do not invent numbers, quotations, company facts, or sources.
- Label a current fact `Reported:` only when it is present in the supplied input and cited as `(Source: <name in that input>)`.
- Do not prefix sections or paragraphs with `Analysis:`.
- Do not open with an evidence-note disclaimer.
- Do not cite companies unless they are written in the supplied input.
- Do not provide stock recommendations, valuation, price targets, or security-level conclusions.

Output reminder:
- Write only the final report.
- Do not describe the prompt package.
- Complete every required section and every required field.
