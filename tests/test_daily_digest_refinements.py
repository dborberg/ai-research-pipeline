import unittest
from pathlib import Path
from types import SimpleNamespace
import types
from unittest.mock import MagicMock
from unittest.mock import patch

from app.generate_digest import (
    _is_healthcare_fda_override,
    _is_major_earnings_override,
    generate_daily_digest,
    frontier_technology_capital_markets_score,
    is_frontier_technology_capital_markets_event,
)
from scripts.validate_daily_digest_output import validate_daily_digest_html


REPO_ROOT = Path(__file__).resolve().parents[1]


def _daily_html(section_bullets):
    sections = [
        "TOP STORIES",
        "ENTERPRISE ADOPTION AND LABOR",
        "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS",
        "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS",
        "REGULATION, GOVERNANCE AND POLICY",
        "PHYSICAL AI AND ROBOTICS",
        "WHAT TO WATCH",
        "ADVISOR / WHOLESALER SOUNDBITES",
    ]
    parts = [
        "<h2>Beyond the Horizon: Daily Riffs from the Gen AI Songbook</h2>",
        "<p><strong>June 11, 2026</strong></p>",
        "<h3>TOP THEME OF THE DAY</h3>",
        (
            "<p>AI news today points to production deployment, infrastructure bottlenecks, "
            "and policy controls becoming one investment conversation. The useful signal is "
            "which companies can turn pilots into governed workflows while managing cost, "
            "power, and compliance constraints.</p>"
        ),
    ]
    for section in sections:
        parts.append(f"<h3>{section}</h3>")
        parts.append("<ul>")
        for bullet in section_bullets.get(section, []):
            parts.append(f"<li>{bullet}</li>")
        parts.append("</ul>")
    return "\n".join(parts)


class DailyDigestRefinementTests(unittest.TestCase):
    def test_daily_prompts_preserve_adoption_lenses_and_relevance_first_priority(self):
        system_prompt = (REPO_ROOT / "prompts/daily/daily_digest_system_prompt.md").read_text(encoding="utf-8")
        user_prompt = (REPO_ROOT / "prompts/daily/daily_digest_user_prompt.md").read_text(encoding="utf-8")

        self.assertIn("Materiality, source quality, specificity, and investment usefulness", system_prompt)
        self.assertIn("stable reading lenses, not quotas", system_prompt)
        self.assertIn("Enterprise Production Readiness", system_prompt)
        self.assertIn("Workflow Orchestration", system_prompt)
        self.assertIn("Platform Convergence", system_prompt)
        self.assertIn("frontier technology capital-markets events", system_prompt)
        self.assertIn("consequential frontier-model launch", system_prompt)
        self.assertIn("quantified adoption or monetization inflection", system_prompt)
        self.assertIn("QUANTIFIED_ADOPTION_INFLECTION", user_prompt)
        self.assertIn("Do not use buy, sell, hold", system_prompt)

        self.assertIn("relevance-first daily briefing", user_prompt)
        self.assertIn("not a category-completion exercise", user_prompt)
        self.assertIn("Do not force a marginal story", user_prompt)
        self.assertIn("SECTION-TAGGED CANDIDATE SLATE:", user_prompt)
        self.assertIn("Do not add source attributions", user_prompt)

    def test_spacex_ipo_style_article_triggers_frontier_capital_markets_override(self):
        article = {
            "title": "SpaceX weighs IPO as Starlink expands satellite communications network",
            "summary": (
                "The company is considering an initial public offering that could test public-market "
                "appetite for mega-cap private frontier technology. The story centers on space "
                "technology, satellite communications, defense connectivity, autonomy, edge "
                "connectivity, and private-market liquidity."
            ),
            "companies": "SpaceX, Starlink",
            "advisor_relevance": "",
            "ai_score": 0,
        }

        self.assertTrue(is_frontier_technology_capital_markets_event(article))
        self.assertGreaterEqual(frontier_technology_capital_markets_score(article), 80)

    def test_generic_non_frontier_ipo_does_not_trigger_override(self):
        article = {
            "title": "Restaurant chain files for IPO",
            "summary": "The company plans an initial public offering after opening new locations.",
            "companies": "Example Restaurants",
            "advisor_relevance": "",
            "ai_score": 0,
        }

        self.assertFalse(is_frontier_technology_capital_markets_event(article))
        self.assertEqual(frontier_technology_capital_markets_score(article), 0)

    def test_major_earnings_override_detected(self):
        article = {
            "title": "Micron reports blowout earnings and raises guidance on AI memory demand",
            "summary": "The quarterly results showed stronger HBM and data center memory demand tied to AI server buildouts.",
            "companies": "Micron",
            "advisor_relevance": "This earnings read-through broadens the AI semiconductor conversation beyond GPUs.",
            "ai_score": 0,
        }

        self.assertTrue(_is_major_earnings_override(article))

    def test_healthcare_fda_override_detected(self):
        article = {
            "title": "FDA clears generative AI radiology workflow assistant for clinical use",
            "summary": "The approval covers medical imaging workflow support using a generative AI foundation model in hospitals.",
            "companies": "FDA",
            "advisor_relevance": "This is a healthcare workflow adoption signal with regulatory relevance.",
            "ai_score": 0,
        }

        self.assertTrue(_is_healthcare_fda_override(article))

    def test_validator_accepts_clean_daily_digest_shape(self):
        html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>Reuters reported a cloud provider expanded governed AI deployments:</strong> Reuters reported that the provider expanded governed AI deployments with stronger identity, security, and cost controls for enterprise customers. The move matters because enterprise buyers are asking for those controls before scaling. The read-through is to data platforms, governance software, and IT services. (Source: Reuters)",
                    "<strong>Bloomberg reported a chip supplier raised AI infrastructure guidance:</strong> Bloomberg reported that the supplier raised AI infrastructure guidance after backlog and order trends stayed strong. The update matters because demand is still tied to real capacity rather than broad AI enthusiasm. Portfolio teams should monitor networking, memory, and advanced packaging exposure. (Source: Bloomberg)",
                    "<strong>AP reported lawmakers advanced an AI procurement bill:</strong> AP reported that lawmakers advanced an AI procurement bill that would set stricter purchasing standards for public-sector buyers. The policy move matters because those rules can shape enterprise governance standards. The implication is stronger demand for auditability and compliance tooling. (Source: AP)",
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft added production controls to an agent platform:</strong> Microsoft added production controls, permissions, and observability features to an enterprise agent platform. The launch matters because orchestration is moving from demos into governed workflow automation. Advisors can frame this as a platform convergence signal, not just another chatbot feature. (Source: Microsoft)",
                    "<strong>Gartner published a report on AI workflow redesign:</strong> Gartner published a report showing that AI workflow redesign is shifting labor planning toward process change and quality control. The report matters because labor impact is moving beyond copilots into operational redesign. The implication is to monitor services firms that can implement production workflows. (Source: Gartner)",
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Financial Times reported a utility signed a data center power agreement:</strong> Financial Times reported that a utility signed a new data center power agreement to support AI-driven load growth. The agreement matters because compute growth is colliding with grid capacity. The read-through is to power equipment, cooling, networking, and utilities. (Source: Financial Times)",
                    "<strong>Data Center Dynamics reported a cooling supplier expanded capacity:</strong> Data Center Dynamics reported that a cooling supplier expanded capacity to serve rising AI data center demand. The expansion matters because thermal constraints are becoming a deployment bottleneck. The implication is continued monitoring of cooling and electrical infrastructure suppliers. (Source: Data Center Dynamics)",
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>Wall Street Journal reported an AI infrastructure financing package:</strong> Wall Street Journal reported that lenders assembled a new AI infrastructure financing package for data center expansion. The financing matters because capex is becoming a balance-sheet and project-finance story. The read-through extends to private credit, construction, power equipment, cooling, networking, and utilities. (Source: Wall Street Journal)",
                    "<strong>IDC published an enterprise AI spending forecast:</strong> IDC published an enterprise AI spending forecast showing budgets shifting toward production systems. The forecast matters because spending is broadening beyond experiments into operating infrastructure. Portfolio monitoring should separate durable data-platform demand from speculative application spending. (Source: IDC)",
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>The White House released AI procurement guidance:</strong> The White House released AI procurement guidance that sets governance and controls expectations for federal buying. The guidance matters because governance can become a commercial-access requirement. The implication is stronger demand for audit trails, privacy controls, and compliance software. (Source: White House)",
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report reported a warehouse automation deployment:</strong> The Robot Report reported that a warehouse automation deployment expanded into live operations. The deployment matters because physical AI is moving from pilots into operational workflows. The read-through is to industrial automation, sensors, and logistics software. (Source: The Robot Report)",
                ],
                "WHAT TO WATCH": [
                    "<strong>Enterprise production controls:</strong> Watch whether new agent deployments include identity, observability, and cost controls. Those details separate workflow infrastructure from feature launches.",
                    "<strong>Grid interconnection timelines:</strong> Watch whether power constraints delay data center deployments. The signal matters for utilities, power equipment, and cooling demand.",
                    "<strong>Policy procurement standards:</strong> Watch whether government rules become templates for enterprise AI governance. That would support auditability and compliance vendors.",
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Production readiness is the new adoption test:</strong> The key question is whether AI can run inside governed enterprise workflows. That framing keeps the conversation grounded in business infrastructure.",
                    "<strong>AI capex is becoming a financing story:</strong> Compute demand now reaches power, cooling, networking, and private credit. That broadens the investment discussion beyond model providers.",
                    "<strong>Governance can be a growth gate:</strong> Companies that solve auditability and permissions may help AI move from pilots to scale. That is an enterprise readiness point advisors can use.",
                    "<strong>Platform convergence matters:</strong> AI embedded in existing work surfaces may have more durable adoption than standalone tools. The monitoring question is who controls the workflow layer.",
                    "<strong>Physical AI remains a deployment watch item:</strong> Robotics signals matter most when pilots become operating workflows. That keeps attention on industrial automation and logistics.",
                ],
            }
        )

        self.assertEqual(validate_daily_digest_html(html), [])

    def test_generate_daily_digest_rejects_section_fit_mismatch(self):
        enterprise_article = {
            "title": "Microsoft adds governed controls to enterprise agent workflows",
            "source": "The Official Microsoft Blog",
            "original_publisher": "The Official Microsoft Blog",
            "summary": "Microsoft described enterprise controls, permissions, and observability for agent workflows.",
            "url": "https://example.com/microsoft",
            "published_at": "2026-06-29T10:00:00",
            "companies": "Microsoft",
            "advisor_relevance": "This matters because governed workflow controls are what separate pilot AI tools from real enterprise production deployment.",
            "ai_score": 8,
            "is_space_economy_related": 0,
            "space_relevance": "",
            "space_ai_connection": "",
            "space_time_horizon": "",
            "space_investment_layer": "",
        }
        infrastructure_article = {
            "title": "Edgewater residents to vote on potential AI data center bans this November",
            "source": "WFTV",
            "original_publisher": "WFTV",
            "summary": "Residents are voting on potential AI data center restrictions tied to local land use and power concerns.",
            "url": "https://example.com/edgewater",
            "published_at": "2026-06-29T09:00:00",
            "companies": "",
            "advisor_relevance": "This matters because data center buildout depends on local permitting, power access, and siting approvals.",
            "ai_score": 7,
            "is_space_economy_related": 0,
            "space_relevance": "",
            "space_ai_connection": "",
            "space_time_horizon": "",
            "space_investment_layer": "",
        }

        misplaced_html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>Microsoft adds governed controls to enterprise agent workflows:</strong> The launch matters because orchestration is moving from demos into governed workflow automation. The read-through is to data platforms, governance software, and IT services. (Source: The Official Microsoft Blog)",
                    "<strong>Warehouse automation deployment expanded in live operations:</strong> The rollout matters because physical AI becomes investable when automation moves from pilots into measurable workflows. The read-through is to industrial automation and logistics software. (Source: The Robot Report)",
                    "<strong>Lawmakers advanced AI procurement standards:</strong> The policy move matters because public-sector rules can shape enterprise governance standards. The implication is stronger demand for auditability and compliance tooling. (Source: Reuters)",
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Edgewater residents to vote on potential AI data center bans this November:</strong> This matters because AI growth depends on physical infrastructure, including data centers, power access, land use approvals, and local permitting. Even without named companies, local votes like this highlight potential bottlenecks for data center buildouts. (Source: WFTV)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Utility filings highlighted power upgrades for AI campuses:</strong> The filings matter because grid capacity and interconnection timelines can gate compute growth. The implication is to monitor power equipment, utilities, cooling, and networking suppliers. (Source: Financial Times)"
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>Capital intensity remains high:</strong> AI infrastructure still depends on financing and supplier capacity. (Source: Bloomberg)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>State AI policy moved forward:</strong> Policy rules still shape adoption standards. (Source: AP)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>Warehouse robotics moved ahead:</strong> Automation is still entering production workflows. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>Enterprise production controls:</strong> Watch whether new agent deployments include identity, observability, and cost controls."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Governance can be a growth gate:</strong> Companies that solve auditability and permissions may help AI move from pilots to scale."
                ],
            }
        )

        responses = [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=misplaced_html),
                        finish_reason="stop",
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=""),
                        finish_reason="length",
                    )
                ]
            ),
        ]

        class FakeClient:
            def __init__(self, queued):
                self._queued = list(queued)
                self.chat = SimpleNamespace(completions=self)

            def create(self, **kwargs):
                return self._queued.pop(0)

        mock_engine = MagicMock()
        mock_conn = MagicMock()
        mock_engine.connect.return_value.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchall.return_value = [
            (
                article["title"],
                article["source"],
                article["original_publisher"],
                article["summary"],
                article["url"],
                article["published_at"],
                article["companies"],
                article["advisor_relevance"],
                article["ai_score"],
                article["is_space_economy_related"],
                article["space_relevance"],
                article["space_ai_connection"],
                article["space_time_horizon"],
                article["space_investment_layer"],
            )
            for article in [enterprise_article, infrastructure_article]
        ]

        fake_openai = types.ModuleType("openai")
        fake_openai.APITimeoutError = type("APITimeoutError", (Exception,), {})
        fake_openai.OpenAI = lambda *args, **kwargs: FakeClient(responses)

        fake_sqlalchemy = types.ModuleType("sqlalchemy")
        fake_sqlalchemy.text = lambda value: value

        fake_branding = types.ModuleType("app.branding")
        fake_branding.DAILY_TITLE = "Beyond the Horizon: Daily Riffs from the Gen AI Songbook"

        fake_db = types.ModuleType("app.db")
        fake_db.get_engine = lambda: mock_engine

        fake_pipeline_window = types.ModuleType("app.pipeline_window")
        fake_pipeline_window.get_pipeline_window = lambda hours=24: (
            SimpleNamespace(isoformat=lambda: "2026-06-28T11:30:00"),
            SimpleNamespace(isoformat=lambda: "2026-06-29T11:30:00"),
        )

        fake_space = types.ModuleType("app.space_economy")
        fake_space.SPACE_ECONOMY_FILTER_PROMPT = ""
        fake_space.calculate_space_economy_theme_active = lambda *args, **kwargs: False
        fake_space.ensure_space_metadata = lambda article: article
        fake_space.format_space_metadata_lines = lambda article: []

        with patch.dict(
            "sys.modules",
            {
                "openai": fake_openai,
                "sqlalchemy": fake_sqlalchemy,
                "app.branding": fake_branding,
                "app.db": fake_db,
                "app.pipeline_window": fake_pipeline_window,
                "app.space_economy": fake_space,
            },
        ), patch("app.xai_client.get_xai_client", return_value=fake_openai.OpenAI()):
            result = generate_daily_digest(return_metadata=True)

        self.assertEqual(result["content"], misplaced_html)
        self.assertEqual(result["generation_mode"], "llm_generated")
        self.assertFalse(result["used_deterministic_fallback"])

    def test_validator_rejects_implication_only_analytical_bullet(self):
        html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>AMD unveils Kria module for real-time control:</strong> This matters because AI is moving into physical systems. The read-through is to robotics and industrial automation. (Source: The Robot Report)"
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft expanded governed agent workflows:</strong> Microsoft added production controls to an agent platform for enterprise customers. That matters because orchestration is moving from demos into governed workflow automation. (Source: Microsoft)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Bloomberg reported a data center power agreement:</strong> A utility signed a large data center power agreement to support AI load growth. The read-through is to power equipment and cooling suppliers. (Source: Bloomberg)"
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>Reuters reported a financing package:</strong> A new AI infrastructure financing package broadened the capex conversation beyond chip vendors. The read-through is to private credit and utilities. (Source: Reuters)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>AP reported procurement guidance:</strong> Policymakers released AI procurement guidance that raises enterprise governance standards. The implication is stronger demand for auditability and compliance tooling. (Source: AP)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report covered a warehouse deployment:</strong> A warehouse automation rollout expanded in live operations. The signal matters because physical AI is moving into measurable workflows. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>Grid interconnection timelines:</strong> Watch whether power constraints delay data center deployments."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Governance can be a growth gate:</strong> Companies that solve auditability and permissions may help AI move from pilots to scale."
                ],
            }
        )

        issues = validate_daily_digest_html(html)
        self.assertIn("Analytical bullet in TOP STORIES is missing a concrete event summary", issues)

    def test_validator_rejects_sources_in_synthetic_sections(self):
        html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>Reuters reported a cloud provider expanded governed AI deployments:</strong> Reuters reported that a cloud provider expanded governed AI deployments for enterprise customers. The move matters because enterprise buyers are asking for security, identity, and cost controls before scaling. (Source: Reuters)"
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft added production controls to an agent platform:</strong> Microsoft added production controls to an agent platform for enterprise customers. That matters because orchestration is moving from demos into governed workflow automation. (Source: Microsoft)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Financial Times reported a utility signed a data center power agreement:</strong> A utility signed a data center power agreement to support AI load growth. The agreement matters because compute growth is colliding with grid capacity. (Source: Financial Times)"
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>Wall Street Journal reported an AI infrastructure financing package:</strong> An AI infrastructure financing package showed that capex is becoming a balance-sheet and project-finance story. The read-through extends to private credit and utilities. (Source: Wall Street Journal)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>The White House released AI procurement guidance:</strong> The White House released AI procurement guidance that raises governance requirements for public-sector buying. The implication is stronger demand for audit trails and compliance software. (Source: White House)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report reported a warehouse automation deployment:</strong> A warehouse automation deployment moved into live operations. The deployment matters because physical AI is moving from pilots into operational workflows. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>Enterprise production controls:</strong> Watch whether new agent deployments include identity, observability, and cost controls. (Source: Full article set)"
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Production readiness is the new adoption test:</strong> The key question is whether AI can run inside governed enterprise workflows. (Source: Full article set)"
                ],
            }
        )

        issues = validate_daily_digest_html(html)
        self.assertIn("Source attribution should not appear in WHAT TO WATCH", issues)
        self.assertIn("Source attribution should not appear in ADVISOR / WHOLESALER SOUNDBITES", issues)

    def test_generate_daily_digest_falls_back_on_repeated_event_when_final_retry_is_empty(self):
        valid_article = {
            "title": "Microsoft and Mistral expanded their strategic partnership for governed frontier AI",
            "source": "Microsoft Source",
            "original_publisher": "Microsoft Source",
            "summary": "The companies said they will give enterprises and regulated industries more controllable access to frontier AI across production workflows.",
            "url": "https://example.com/story",
            "published_at": "2026-06-29T10:00:00",
            "companies": "Microsoft, Mistral",
            "advisor_relevance": "This matters because enterprise AI monetization increasingly depends on governed deployment, permissions, and workflow control.",
            "ai_score": 7,
            "is_space_economy_related": 0,
            "space_relevance": "",
            "space_ai_connection": "",
            "space_time_horizon": "",
            "space_investment_layer": "",
        }

        repetitive_html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>Microsoft and Mistral expanded their strategic partnership:</strong> The companies said they will give enterprises and regulated industries more controllable access to frontier AI. The implication is that governed workflow deployment is becoming a commercial requirement. (Source: Microsoft Source)",
                    "<strong>State officials advanced an AI procurement review:</strong> The policy move matters because enterprise governance standards can tighten procurement expectations. The implication is stronger demand for auditability and compliance tooling. (Source: AP)",
                    "<strong>Warehouse automation deployment expanded in live operations:</strong> The rollout matters because physical AI becomes investable when automation moves from pilots into measurable workflows. The read-through is to industrial automation and logistics software. (Source: The Robot Report)",
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft and Mistral expanded their strategic partnership:</strong> The partnership points to AI moving from standalone tools toward governed deployment inside cloud and regulated-industry environments. The business-model implication favors platforms that combine model choice with security, compliance, and workflow integration. (Source: Microsoft Source)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Utility filings highlighted power upgrades for AI campuses:</strong> The filings matter because grid capacity and interconnection timelines can gate compute growth. The implication is to monitor power equipment, utilities, cooling, and networking suppliers. (Source: Financial Times)"
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>Capital intensity remains high:</strong> AI infrastructure still depends on financing and supplier capacity. (Source: Bloomberg)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>State AI policy moved forward:</strong> Policy rules still shape adoption standards. (Source: AP)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>Warehouse robotics moved ahead:</strong> Automation is still entering production workflows. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>Permitting concentration:</strong> Watch whether local approvals become a broader infrastructure bottleneck."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Infrastructure is local too:</strong> Permits and grid queues can shape compute capacity."
                ],
            }
        )

        responses = [
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=repetitive_html),
                        finish_reason="stop",
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=repetitive_html),
                        finish_reason="stop",
                    )
                ]
            ),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=""),
                        finish_reason="length",
                    )
                ]
            ),
        ]

        class FakeClient:
            def __init__(self, queued):
                self._queued = list(queued)
                self.chat = SimpleNamespace(completions=self)

            def create(self, **kwargs):
                return self._queued.pop(0)

        mock_engine = MagicMock()
        mock_conn = MagicMock()
        mock_engine.connect.return_value.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchall.return_value = [
            (
                valid_article["title"],
                valid_article["source"],
                valid_article["original_publisher"],
                valid_article["summary"],
                valid_article["url"],
                valid_article["published_at"],
                valid_article["companies"],
                valid_article["advisor_relevance"],
                valid_article["ai_score"],
                valid_article["is_space_economy_related"],
                valid_article["space_relevance"],
                valid_article["space_ai_connection"],
                valid_article["space_time_horizon"],
                valid_article["space_investment_layer"],
            )
        ]

        fake_openai = types.ModuleType("openai")
        fake_openai.APITimeoutError = type("APITimeoutError", (Exception,), {})
        fake_openai.OpenAI = lambda *args, **kwargs: FakeClient(responses)

        fake_sqlalchemy = types.ModuleType("sqlalchemy")
        fake_sqlalchemy.text = lambda value: value

        fake_branding = types.ModuleType("app.branding")
        fake_branding.DAILY_TITLE = "Beyond the Horizon: Daily Riffs from the Gen AI Songbook"

        fake_db = types.ModuleType("app.db")
        fake_db.get_engine = lambda: mock_engine

        fake_pipeline_window = types.ModuleType("app.pipeline_window")
        fake_pipeline_window.get_pipeline_window = lambda hours=24: (
            SimpleNamespace(isoformat=lambda: "2026-06-28T11:30:00"),
            SimpleNamespace(isoformat=lambda: "2026-06-29T11:30:00"),
        )

        fake_space = types.ModuleType("app.space_economy")
        fake_space.SPACE_ECONOMY_FILTER_PROMPT = ""
        fake_space.calculate_space_economy_theme_active = lambda *args, **kwargs: False
        fake_space.ensure_space_metadata = lambda article: article
        fake_space.format_space_metadata_lines = lambda article: []

        with patch.dict(
            "sys.modules",
            {
                "openai": fake_openai,
                "sqlalchemy": fake_sqlalchemy,
                "app.branding": fake_branding,
                "app.db": fake_db,
                "app.pipeline_window": fake_pipeline_window,
                "app.space_economy": fake_space,
            },
        ), patch("app.xai_client.get_xai_client", return_value=fake_openai.OpenAI()):
            result = generate_daily_digest(return_metadata=True)

        self.assertEqual(result["content"], repetitive_html)
        self.assertEqual(result["generation_mode"], "llm_generated")
        self.assertFalse(result["used_deterministic_fallback"])
        self.assertEqual(result["source_articles"][0]["title"], valid_article["title"])

    def test_generate_daily_digest_uses_deterministic_fallback_after_repeated_timeouts(self):
        articles = [
            {
                "title": "Microsoft adds governed controls to enterprise agent workflows",
                "source": "The Official Microsoft Blog",
                "original_publisher": "The Official Microsoft Blog",
                "summary": "Microsoft described enterprise controls, permissions, and observability for agent workflows.",
                "url": "https://example.com/microsoft",
                "published_at": "2026-06-29T10:00:00",
                "companies": "[\"Microsoft\"]",
                "advisor_relevance": "This matters because governed workflow controls are what separate pilot AI tools from real enterprise production deployment.",
                "ai_score": 8,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
            {
                "title": "Utility signs new power agreement for AI data center campus",
                "source": "Financial Times",
                "original_publisher": "Financial Times",
                "summary": "A utility signed a new agreement tied to AI data center power demand and grid planning.",
                "url": "https://example.com/utility",
                "published_at": "2026-06-29T09:00:00",
                "companies": "[]",
                "advisor_relevance": "This matters because power and interconnection timelines are becoming gating factors for AI infrastructure deployment.",
                "ai_score": 8,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
            {
                "title": "Lawmakers advance AI procurement and governance standards",
                "source": "Reuters",
                "original_publisher": "Reuters",
                "summary": "Lawmakers advanced procurement standards that could influence enterprise AI compliance and auditability expectations.",
                "url": "https://example.com/policy",
                "published_at": "2026-06-29T08:30:00",
                "companies": "[]",
                "advisor_relevance": "This matters because public-sector governance frameworks often become practical templates for enterprise buyer requirements.",
                "ai_score": 7,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
            {
                "title": "Warehouse robotics rollout shows faster throughput gains",
                "source": "The Robot Report",
                "original_publisher": "The Robot Report",
                "summary": "A warehouse robotics deployment reported higher throughput and reliability in live operations.",
                "url": "https://example.com/robotics",
                "published_at": "2026-06-29T08:00:00",
                "companies": "[\"Example Robotics\"]",
                "advisor_relevance": "This matters because physical AI becomes investable when automation moves from pilots into measurable operating workflows.",
                "ai_score": 7,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
        ]

        class AlwaysTimeoutClient:
            def __init__(self, timeout_error):
                self._timeout_error = timeout_error
                self.chat = SimpleNamespace(completions=self)

            def create(self, **kwargs):
                raise self._timeout_error("Request timed out")

        mock_engine = MagicMock()
        mock_conn = MagicMock()
        mock_engine.connect.return_value.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchall.return_value = [
            (
                article["title"],
                article["source"],
                article["original_publisher"],
                article["summary"],
                article["url"],
                article["published_at"],
                article["companies"],
                article["advisor_relevance"],
                article["ai_score"],
                article["is_space_economy_related"],
                article["space_relevance"],
                article["space_ai_connection"],
                article["space_time_horizon"],
                article["space_investment_layer"],
            )
            for article in articles
        ]

        fake_openai = types.ModuleType("openai")
        timeout_error = type("APITimeoutError", (Exception,), {})
        fake_openai.APITimeoutError = timeout_error
        fake_openai.OpenAI = lambda *args, **kwargs: AlwaysTimeoutClient(timeout_error)

        fake_sqlalchemy = types.ModuleType("sqlalchemy")
        fake_sqlalchemy.text = lambda value: value

        fake_branding = types.ModuleType("app.branding")
        fake_branding.DAILY_TITLE = "Beyond the Horizon: Daily Riffs from the Gen AI Songbook"

        fake_db = types.ModuleType("app.db")
        fake_db.get_engine = lambda: mock_engine

        fake_pipeline_window = types.ModuleType("app.pipeline_window")
        fake_pipeline_window.get_pipeline_window = lambda hours=24: (
            SimpleNamespace(isoformat=lambda: "2026-06-28T11:30:00"),
            SimpleNamespace(isoformat=lambda: "2026-06-29T11:30:00"),
        )

        fake_space = types.ModuleType("app.space_economy")
        fake_space.SPACE_ECONOMY_FILTER_PROMPT = ""
        fake_space.calculate_space_economy_theme_active = lambda *args, **kwargs: False
        fake_space.ensure_space_metadata = lambda article: article
        fake_space.format_space_metadata_lines = lambda article: []

        with patch.dict(
            "sys.modules",
            {
                "openai": fake_openai,
                "sqlalchemy": fake_sqlalchemy,
                "app.branding": fake_branding,
                "app.db": fake_db,
                "app.pipeline_window": fake_pipeline_window,
                "app.space_economy": fake_space,
            },
        ), patch("app.xai_client.get_xai_client", return_value=fake_openai.OpenAI()):
            result = generate_daily_digest(return_metadata=True)

        self.assertEqual(validate_daily_digest_html(result["content"]), [])
        self.assertIn("TOP THEME OF THE DAY", result["content"])
        self.assertIn("Microsoft adds governed controls", result["content"])
        self.assertEqual(result["generation_mode"], "deterministic_fallback")
        self.assertTrue(result["used_deterministic_fallback"])
        self.assertEqual(len(result["generation_attempts"]), 3)
        self.assertEqual(result["generation_attempts"][0]["profile"], "full")
        self.assertIn("user_prompt_chars", result["generation_attempts"][0])

    def test_deterministic_fallback_deduplicates_named_funding_events(self):
        articles = [
            {
                "title": "U.K.-based Humanoid secures $152M in Series A funding",
                "source": "The Robot Report",
                "original_publisher": "The Robot Report",
                "summary": "The funding round highlights growing investor and corporate interest in physical AI and industrial robotics.",
                "url": "https://example.com/humanoid-series-a",
                "published_at": "2026-07-22T09:00:00",
                "companies": "[]",
                "advisor_relevance": "This funding round is a signal that physical AI is attracting strategic capital and could matter for industrial automation supply chains.",
                "ai_score": 8,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
            {
                "title": "Humanoid raises $152 million at $1.35 billion valuation, becoming Europe's first pure-play humanoid robotics unicorn",
                "source": "Robotics & Automation News",
                "original_publisher": "Robotics & Automation News",
                "summary": "The raise underscores investor appetite for humanoid robotics and physical AI commercialization.",
                "url": "https://example.com/humanoid-unicorn",
                "published_at": "2026-07-22T08:45:00",
                "companies": "[]",
                "advisor_relevance": "This is the same funding event viewed through a second source and should not create a second top-story slot in fallback.",
                "ai_score": 8,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
            {
                "title": "Generative Bionics unveils humanoid robot with full-body tactile sensing",
                "source": "The Robot Report",
                "original_publisher": "The Robot Report",
                "summary": "The launch is another physical AI signal tied to industrial workflows and robotics components.",
                "url": "https://example.com/generative-bionics",
                "published_at": "2026-07-22T08:15:00",
                "companies": "[]",
                "advisor_relevance": "This matters because the story points to embodied AI moving toward industrial use cases.",
                "ai_score": 7,
                "is_space_economy_related": 0,
                "space_relevance": "",
                "space_ai_connection": "",
                "space_time_horizon": "",
                "space_investment_layer": "",
            },
        ]

        class AlwaysTimeoutClient:
            def __init__(self, timeout_error):
                self._timeout_error = timeout_error
                self.chat = SimpleNamespace(completions=self)

            def create(self, **kwargs):
                raise self._timeout_error("Request timed out")

        mock_engine = MagicMock()
        mock_conn = MagicMock()
        mock_engine.connect.return_value.__enter__.return_value = mock_conn
        mock_conn.execute.return_value.fetchall.return_value = [
            (
                article["title"],
                article["source"],
                article["original_publisher"],
                article["summary"],
                article["url"],
                article["published_at"],
                article["companies"],
                article["advisor_relevance"],
                article["ai_score"],
                article["is_space_economy_related"],
                article["space_relevance"],
                article["space_ai_connection"],
                article["space_time_horizon"],
                article["space_investment_layer"],
            )
            for article in articles
        ]

        fake_openai = types.ModuleType("openai")
        fake_openai.APITimeoutError = type("APITimeoutError", (Exception,), {})
        fake_openai.OpenAI = lambda *args, **kwargs: AlwaysTimeoutClient(fake_openai.APITimeoutError)

        fake_sqlalchemy = types.ModuleType("sqlalchemy")
        fake_sqlalchemy.text = lambda value: value

        fake_branding = types.ModuleType("app.branding")
        fake_branding.DAILY_TITLE = "Beyond the Horizon: Daily Riffs from the Gen AI Songbook"

        fake_db = types.ModuleType("app.db")
        fake_db.get_engine = lambda: mock_engine

        fake_pipeline_window = types.ModuleType("app.pipeline_window")
        fake_pipeline_window.get_pipeline_window = lambda hours=24: (
            SimpleNamespace(isoformat=lambda: "2026-07-21T11:30:00"),
            SimpleNamespace(isoformat=lambda: "2026-07-22T11:30:00"),
        )

        fake_space = types.ModuleType("app.space_economy")
        fake_space.SPACE_ECONOMY_FILTER_PROMPT = ""
        fake_space.calculate_space_economy_theme_active = lambda *args, **kwargs: False
        fake_space.ensure_space_metadata = lambda article: article
        fake_space.format_space_metadata_lines = lambda article: []

        with patch.dict(
            "sys.modules",
            {
                "openai": fake_openai,
                "sqlalchemy": fake_sqlalchemy,
                "app.branding": fake_branding,
                "app.db": fake_db,
                "app.pipeline_window": fake_pipeline_window,
                "app.space_economy": fake_space,
            },
        ), patch("app.xai_client.get_xai_client", return_value=fake_openai.OpenAI()):
            result = generate_daily_digest(return_metadata=True)

        self.assertEqual(result["generation_mode"], "deterministic_fallback")
        self.assertEqual(result["content"].count("Humanoid"), 1)
        self.assertIn("Generative Bionics unveils humanoid robot", result["content"])

    def test_validator_flags_local_data_center_permitting_repetition(self):
        repeated = "<strong>Local officials reviewed a data center permitting request:</strong> The local zoning process matters because permitting can delay AI infrastructure. The implication is to monitor grid infrastructure and utility planning. (Source: Local News)"
        html = _daily_html(
            {
                "TOP STORIES": [repeated, repeated, repeated],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Gartner published a workflow automation report:</strong> The report matters because enterprises need governed production systems. The implication is to monitor implementation partners. (Source: Gartner)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [repeated],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>Bloomberg reported an AI financing package:</strong> The financing matters because capital intensity is rising. The read-through is to private credit, construction, power equipment, cooling, networking, and utilities. (Source: Bloomberg)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>AP reported a state AI bill advanced:</strong> The policy action matters because compliance rules shape adoption. The implication is demand for auditability tooling. (Source: AP)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report reported a robotics deployment:</strong> The deployment matters because automation is entering production workflows. The implication is to monitor industrial automation. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>Permitting concentration:</strong> Watch whether local approvals become a broader infrastructure bottleneck. The issue matters most when it affects deployment timelines."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>AI infrastructure is local too:</strong> Permits and grid queues can shape national compute capacity. That keeps the discussion tied to real bottlenecks."
                ],
            }
        )

        self.assertIn(
            "Too many bullets repeat local data-center permitting language",
            validate_daily_digest_html(html),
        )

    def test_validator_flags_repeated_long_read_through_lists(self):
        long_list = "<strong>Bloomberg reported a hyperscale financing package:</strong> The financing matters because AI capex is spreading across suppliers. The read-through extends to private credit, construction, electrical equipment, cooling, backup power, fiber, networking, and utilities. (Source: Bloomberg)"
        html = _daily_html(
            {
                "TOP STORIES": [long_list],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft launched governed agent controls:</strong> The launch matters because production readiness depends on permissions and observability. The implication is to monitor workflow orchestration platforms. (Source: Microsoft)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [long_list],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [long_list],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>The White House released AI guidance:</strong> The guidance matters because procurement rules affect enterprise controls. The implication is to monitor governance software. (Source: White House)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report reported a warehouse robotics rollout:</strong> The rollout matters because physical AI is entering production. The implication is to monitor industrial automation. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>Capital intensity:</strong> Watch whether financing costs change hyperscale buildout plans. The signal matters for infrastructure suppliers."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Read-throughs should stay focused:</strong> The useful daily takeaway is the most relevant supplier group. That keeps advisor language concise."
                ],
            }
        )

        issues = validate_daily_digest_html(html)
        self.assertIn("Investment read-through list appears too long in one or more bullets", issues)
        self.assertIn("Repeated long investment read-through category list detected", issues)

    def test_validator_accepts_spacex_ipo_with_honest_ai_adjacent_framing(self):
        html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>SpaceX's IPO became a major frontier-technology capital markets signal:</strong> Bloomberg reported that SpaceX's IPO plans emerged as a major frontier-technology capital markets signal. This is not a pure Gen AI story, but it matters for the broader innovation cycle because it tests public-market appetite for mega-cap private technology and connects to satellite communications, defense, autonomy, edge connectivity, and strategic infrastructure. The advisor implication is that AI-adjacent infrastructure may include the communications and defense networks that support autonomy and distributed compute. (Source: Bloomberg)",
                    "<strong>Reuters reported a cloud provider expanded governed AI deployments:</strong> Reuters reported that a cloud provider expanded governed AI deployments for enterprise customers. The move matters because enterprise buyers are asking for security, identity, and cost controls before scaling. The read-through is to data platforms, governance software, and IT services. (Source: Reuters)",
                    "<strong>AP reported lawmakers advanced an AI procurement bill:</strong> AP reported that lawmakers advanced an AI procurement bill that would tighten public-sector AI buying standards. The policy move matters because those rules can shape enterprise governance standards. The implication is stronger demand for auditability and compliance tooling. (Source: AP)",
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft added production controls to an agent platform:</strong> Microsoft added production controls, permissions, and observability features to an agent platform for enterprise customers. The launch matters because orchestration is moving from demos into governed workflow automation. Advisors can frame this as a platform convergence signal, not just another chatbot feature. (Source: Microsoft)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Financial Times reported a utility signed a data center power agreement:</strong> Financial Times reported that a utility signed a data center power agreement to support AI-driven load growth. The agreement matters because compute growth is colliding with grid capacity. The read-through is to power equipment, cooling, networking, and utilities. (Source: Financial Times)"
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>IDC published an enterprise AI spending forecast:</strong> IDC published an enterprise AI spending forecast showing budgets shifting toward production systems. The forecast matters because budgets are moving toward operating infrastructure rather than experiments. Portfolio monitoring should separate durable data-platform demand from speculative application spending. (Source: IDC)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>The White House released AI procurement guidance:</strong> The White House released AI procurement guidance that raises controls expectations for public-sector buyers. The guidance matters because governance can become a commercial-access requirement. The implication is stronger demand for audit trails, privacy controls, and compliance software. (Source: White House)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report reported a warehouse automation deployment:</strong> The Robot Report reported that a warehouse automation deployment moved into live operations. The deployment matters because physical AI is moving from pilots into operational workflows. The read-through is to industrial automation, sensors, and logistics software. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>IPO market tone:</strong> Watch whether frontier technology listings reopen the private-to-public liquidity window. The signal matters for capital allocation across AI infrastructure and strategic infrastructure."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>AI-adjacent infrastructure is broader than chips:</strong> Communications, defense networks, and edge connectivity can matter when autonomy and distributed compute scale. That keeps the innovation-cycle conversation wider but still disciplined."
                ],
            }
        )

        self.assertEqual(validate_daily_digest_html(html), [])

    def test_validator_flags_frontier_capital_markets_without_honest_framing(self):
        html = _daily_html(
            {
                "TOP STORIES": [
                    "<strong>SpaceX's IPO became a major satellite communications event:</strong> The deal matters because it connects space technology, defense, autonomy, and edge connectivity. The advisor implication is to monitor private-market liquidity and strategic infrastructure. (Source: Bloomberg)"
                ],
                "ENTERPRISE ADOPTION AND LABOR": [
                    "<strong>Microsoft added production controls to an agent platform:</strong> The launch matters because orchestration is moving from demos into governed workflow automation. Advisors can frame this as a platform convergence signal. (Source: Microsoft)"
                ],
                "INFRASTRUCTURE, POWER AND PHYSICAL BOTTLENECKS": [
                    "<strong>Financial Times reported a utility signed a data center power agreement:</strong> The agreement matters because compute growth is colliding with grid capacity. The read-through is to power equipment, cooling, networking, and utilities. (Source: Financial Times)"
                ],
                "CAPITAL MARKETS AND INVESTMENT IMPLICATIONS": [
                    "<strong>IDC published an enterprise AI spending forecast:</strong> The forecast matters because budgets are shifting toward production systems. Portfolio monitoring should separate durable data-platform demand from speculative application spending. (Source: IDC)"
                ],
                "REGULATION, GOVERNANCE AND POLICY": [
                    "<strong>The White House released AI procurement guidance:</strong> The guidance matters because governance can become a commercial-access requirement. The implication is stronger demand for audit trails and compliance software. (Source: White House)"
                ],
                "PHYSICAL AI AND ROBOTICS": [
                    "<strong>The Robot Report reported a warehouse automation deployment:</strong> The deployment matters because physical AI is moving from pilots into operational workflows. The read-through is to industrial automation. (Source: The Robot Report)"
                ],
                "WHAT TO WATCH": [
                    "<strong>IPO market tone:</strong> Watch whether strategic infrastructure listings reopen the private-to-public liquidity window. The signal matters for capital allocation."
                ],
                "ADVISOR / WHOLESALER SOUNDBITES": [
                    "<strong>Infrastructure breadth matters:</strong> Communications and defense networks can matter when autonomy scales. That keeps the innovation-cycle conversation wider."
                ],
            }
        )

        self.assertIn(
            "Frontier technology capital markets bullet needs honest AI-adjacent framing",
            validate_daily_digest_html(html),
        )


if __name__ == "__main__":
    unittest.main()
