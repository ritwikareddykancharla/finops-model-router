"""Generator and loader for the standardized 50-task Enterprise Workflow dataset."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import StepCategory, resolve_repo_root

_ENTERPRISE_DOMAINS: list[dict[str, Any]] = [
    {
        "domain": "Financial Services",
        "scenarios": [
            (
                "KYC Onboarding Document Verification",
                "corporate charter, beneficial ownership table, tax TIN, passport expiry",
                "OFAC sanctions exception and cross-border AML beneficial ownership control policy",
            ),
            (
                "Commercial Loan Covenant Monitoring",
                "quarterly EBITDA, debt-to-equity ratio, interest coverage, borrower covenant dates",
                "multi-step covenant breach waterfall impact and waiver risk mitigation trade-off",
            ),
            (
                "Wire Transfer Anomaly Investigation",
                "SWIFT MT103 fields, originator BIC, beneficiary IBAN, transfer amount, value date",
                "multi-step fraud correlation across velocity rules and SAR escalation policy",
            ),
            (
                "Wealth Advisory Suitability Review",
                "client risk profile, portfolio allocation, fee schedule, investment horizon",
                "fiduciary suitability policy synthesis under SEC Reg BI and conflict disclosures",
            ),
            (
                "Treasury Liquidity Forecasting",
                "regional cash balances, FX forwards, maturing commercial paper, counterparty limits",
                "multi-step stress-test reconciliation across intraday liquidity buffers and Basel III LCR",
            ),
        ],
    },
    {
        "domain": "Healthcare & Life Sciences",
        "scenarios": [
            (
                "Prior Authorization Clinical Packet Intake",
                "CPT codes, ICD-10 diagnosis, provider NPI, clinical notes date, member ID",
                "HIPAA medical necessity policy synthesis against payer clinical guidelines",
            ),
            (
                "Pharmacovigilance Adverse Event Triage",
                "drug lot number, patient age band, onset timestamp, reporter contact, symptoms",
                "multi-step causality assessment and FDA MedWatch 15-day regulatory escalation",
            ),
            (
                "Hospital Revenue Cycle Denial Recovery",
                "EOB denial code, billed charges, modifier codes, admission timestamp",
                "multi-step root cause reconciliation and clinical appeal letter policy synthesis",
            ),
            (
                "Clinical Trial Protocol Deviation Review",
                "site ID, subject cohort, dosing timestamp, lab variance metrics",
                "GCP regulatory compliance synthesis and IRB reporting remediation plan",
            ),
            (
                "Medical Device Post-Market Surveillance",
                "UDI serial, firmware build, malfunction category, facility region",
                "multi-step failure mode dependency analysis and recall governance policy",
            ),
        ],
    },
    {
        "domain": "Insurance & Actuarial",
        "scenarios": [
            (
                "Commercial Property FNOL Claim Intake",
                "policy number, loss location, peril type, estimated damages, adjuster region",
                "coverage exclusion policy synthesis and subrogation recovery trade-off analysis",
            ),
            (
                "Workers Compensation Reserve Re-Evaluation",
                "claimant wage history, medical billings, injury classification, return-to-work dates",
                "multi-step actuarial reserve sensitivity analysis and state statutory compliance",
            ),
            (
                "Cyber Insurance Underwriting Assessment",
                "MFA coverage, EDR vendor, SOC2 audit date, backup RPO, annual revenue",
                "multi-step ransomware exposure reasoning and policy endorsement conditions",
            ),
            (
                "Auto Fleet Claims Fraud Detection",
                "VIN, telematics speed trace, repair shop ID, witness statements",
                "multi-step anomaly investigation across staged-collision indicators and SIU referral",
            ),
            (
                "Reinsurance Treaty Cession Reconciliation",
                "treaty layer, attachment point, ceded premium, loss bordereaux",
                "multi-step proportional vs excess-of-loss allocation reconciliation and audit memo",
            ),
        ],
    },
    {
        "domain": "Enterprise Procurement & AP",
        "scenarios": [
            (
                "Three-Way Invoice & PO Matching",
                "PO number, invoice line items, receiving slip quantities, unit price, VAT rate",
                "multi-step price variance root cause reconciliation and AP hold release policy",
            ),
            (
                "SaaS Vendor Renewal Negotiation Prep",
                "seat utilization, contract renewal date, uplift cap, SLA credits",
                "multi-step TCO trade-off comparison and procurement fallback negotiation strategy",
            ),
            (
                "Third-Party Supplier Risk Screening",
                "DUNS number, ISO 27001 status, financial credit tier, sub-processor list",
                "third-party risk governance policy synthesis and contractual DPA remediation",
            ),
            (
                "Capital Expenditure Approval Routing",
                "cost center, depreciation class, CapEx quote, ROI payback months",
                "multi-step financial sensitivity analysis and delegation-of-authority policy check",
            ),
            (
                "Global Freight Invoice Audit",
                "bill of lading, HS tariff codes, demurrage fees, carrier SCAC",
                "multi-step tariff classification dispute analysis and customs compliance recovery",
            ),
        ],
    },
    {
        "domain": "Legal & Regulatory Compliance",
        "scenarios": [
            (
                "Master Services Agreement Redline Review",
                "indemnity cap, governing law, termination notice, IP ownership clauses",
                "contract clause conflict policy synthesis and legal exception approval memo",
            ),
            (
                "GDPR Data Subject Access Request Fulfillment",
                "data subject ID, residency country, application systems, retention window",
                "multi-jurisdiction GDPR Article 15/17 exemption policy synthesis and audit trail",
            ),
            (
                "SOX IT General Controls Evidence Audit",
                "change ticket IDs, approver separation, production deploy timestamps, access logs",
                "SOX 404 control deficiency assessment and remediation plan synthesis",
            ),
            (
                "AI Governance Model Risk Intake",
                "model provider, training data lineage, PII fields, latency SLA, business owner",
                "EU AI Act & NIST AI RMF regulatory classification and guardrail policy synthesis",
            ),
            (
                "Antitrust M&A Clean-Room Document Triage",
                "counterparty names, market share tables, pricing memos, custodian metadata",
                "multi-step privilege & competitive sensitivity review with counsel escalation policy",
            ),
        ],
    },
    {
        "domain": "Cybersecurity & SOC Operations",
        "scenarios": [
            (
                "Cloud IAM Privilege Escalation Alert",
                "AWS ARN, CloudTrail event ID, source IP, assumed role session, region",
                "multi-step lateral movement root cause reasoning and least-privilege remediation",
            ),
            (
                "Phishing Campaign Incident Triage",
                "sender SPF/DKIM headers, malicious URLs, impacted mailboxes, attachment hashes",
                "multi-step blast-radius correlation and containment playbook synthesis",
            ),
            (
                "Zero-Day CVE Patch Prioritization",
                "CVE ID, CVSS vector, container image digests, internet-facing ingress rules",
                "multi-step exploitability trade-off analysis and emergency change-board justification",
            ),
            (
                "DLP Exfiltration Policy Violation Review",
                "endpoint hostname, classified file tags, destination SaaS domain, byte volume",
                "insider-threat governance policy synthesis and HR/Legal escalation recommendation",
            ),
            (
                "PCI-DSS Network Segmentation Verification",
                "CIDR ranges, firewall rule IDs, cardholder data environment tags, scan timestamps",
                "PCI-DSS v4.0 compliance gap synthesis and compensating control justification",
            ),
        ],
    },
    {
        "domain": "Supply Chain & Manufacturing",
        "scenarios": [
            (
                "Tier-2 Semiconductor Shortage Reallocation",
                "SKU BOM, fab lead times, safety stock levels, customer SLA penalty clauses",
                "multi-step allocation optimization trade-off across priority OEM accounts",
            ),
            (
                "Cold-Chain Excursion Quality Disposition",
                "IoT sensor logs, temperature breach duration, batch ID, warehouse node",
                "quality assurance policy synthesis and stability-study disposition decision",
            ),
            (
                "Port Disruption Alternate Routing Plan",
                "container IDs, vessel ETA, rail capacity quotes, customs port codes",
                "multi-step landed-cost vs SLA delay sensitivity analysis for logistics rerouting",
            ),
            (
                "Plant Predictive Maintenance Work Order",
                "PLC vibration telemetry, asset serial, maintenance history, spare part inventory",
                "multi-step failure root cause diagnosis and scheduled downtime trade-off plan",
            ),
            (
                "ESG Scope-3 Supplier Emissions Rollup",
                "supplier spend, emission factors, transport ton-km, reporting period",
                "CSRD sustainability disclosure policy synthesis and data-gap remediation roadmap",
            ),
        ],
    },
    {
        "domain": "Tax & External Audit",
        "scenarios": [
            (
                "Multi-State Sales Tax Nexus Review",
                "state revenue totals, transaction counts, physical warehouse flags, filing dates",
                "multi-jurisdiction economic nexus policy synthesis and voluntary disclosure strategy",
            ),
            (
                "R&D Tax Credit Qualifying Expense Audit",
                "project codes, engineering payroll hours, cloud compute invoices, contractor W-9s",
                "IRC Section 41 qualification policy synthesis and audit-ready technical substantiation",
            ),
            (
                "Intercompany Transfer Pricing Check",
                "entity jurisdictions, intercompany service fees, markup percentages, FX rates",
                "OECD arm's-length benchmark reasoning and tax treaty adjustment analysis",
            ),
            (
                "Lease Accounting ASC 842 Extraction",
                "lease commencement, renewal options, escalation index, incremental borrowing rate",
                "multi-step ROU asset and lease liability reconciliation with footnote disclosure policy",
            ),
            (
                "Fixed Asset Impairment Trigger Assessment",
                "CGU carrying value, discounted cash projections, discount rate, market comps",
                "multi-step valuation sensitivity analysis and external audit workpaper synthesis",
            ),
        ],
    },
    {
        "domain": "HR & Workforce Operations",
        "scenarios": [
            (
                "Global Mobility Visa & Tax Equalization Intake",
                "employee grade, home/host country, assignment duration, payroll split",
                "cross-border immigration & permanent establishment policy synthesis",
            ),
            (
                "Executive Compensation Benchmarking Brief",
                "role level, peer cohort medians, equity vesting schedule, bonus targets",
                "multi-step pay-for-performance trade-off analysis for compensation committee memo",
            ),
            (
                "Employee Relations Case Triage",
                "case category, site location, policy clauses referenced, timeline dates",
                "workplace governance policy synthesis and impartial investigation protocol",
            ),
            (
                "Enterprise Skills Taxonomy Normalization",
                "job family codes, certification names, tenure bands, proficiency ratings",
                "multi-step workforce reskilling gap analysis and internal mobility recommendation",
            ),
            (
                "Benefits Open-Enrollment Exception Review",
                "qualifying life event date, dependent records, plan code, payroll deduction",
                "ERISA Section 125 plan compliance policy synthesis and exception determination",
            ),
        ],
    },
    {
        "domain": "Enterprise Customer & IT Ops",
        "scenarios": [
            (
                "Enterprise Sev-1 Outage Postmortem Synthesis",
                "incident timeline, affected microservices, error budget burn, customer tickets",
                "multi-step systemic root cause reasoning and architectural reliability remediation",
            ),
            (
                "B2B Strategic Account Churn Risk Escalation",
                "ARR, NPS trend, open P1 defects, executive sponsor changes, renewal date",
                "multi-step retention trade-off analysis and executive save-plan synthesis",
            ),
            (
                "Cloud FinOps Reserved Instance Right-Sizing",
                "EC2/ECS utilization metrics, idle GPU hours, Savings Plan coverage, tags",
                "multi-step commitment portfolio optimization and workload migration recommendation",
            ),
            (
                "ITSM Change Advisory Board Risk Scoring",
                "change window, rollback plan, blast radius services, test coverage metrics",
                "multi-step production dependency risk analysis and CAB approval condition synthesis",
            ),
            (
                "Contact Center Quality & Script Compliance",
                "call transcript metadata, disclosure timestamps, disposition code, handle time",
                "regulatory call-recording disclosure compliance synthesis and coaching action plan",
            ),
        ],
    },
]


def build_50_task_dataset() -> dict[str, Any]:
    """Generate 50 deterministic multi-step enterprise workflow tasks (200 total steps)."""
    tasks: list[dict[str, Any]] = []
    task_idx = 1

    for domain_group in _ENTERPRISE_DOMAINS:
        domain = domain_group["domain"]
        for title, extract_fields, complex_focus in domain_group["scenarios"]:
            task_id = f"ENT-{task_idx:03d}"
            is_policy = any(
                kw in complex_focus.lower()
                for kw in ("policy", "compliance", "regulatory", "sox", "gdpr", "hipaa", "pci", "erisa")
            )
            complex_category = (
                StepCategory.POLICY_SYNTHESIS.value
                if is_policy
                else StepCategory.MULTI_STEP_REASONING.value
            )

            # Alternate 3-step and 4-step enterprise workflows to mirror real production mix
            # (~72% simple extraction/triage/formatting steps, ~28% complex reasoning/policy steps)
            steps = [
                {
                    "step_id": f"{task_id}-s1",
                    "name": "Structured Entity Extraction",
                    "category_hint": StepCategory.EXTRACTION.value,
                    "expected_output_tokens": 210,
                    "prompt": (
                        f"[{domain}] Extract structured key-value fields ({extract_fields}) "
                        f"from the incoming enterprise dossier for '{title}'. Return clean field mappings."
                    ),
                    "ground_truth_keywords": [k.strip() for k in extract_fields.split(",")[:4]],
                },
                {
                    "step_id": f"{task_id}-s2",
                    "name": "Intent & Priority Triage",
                    "category_hint": StepCategory.INTENT_TRIAGE.value,
                    "expected_output_tokens": 160,
                    "prompt": (
                        f"[{domain}] Classify business intent, SLA severity tier (P1-P4), "
                        f"and owning operational queue for workflow '{title}' based on extracted metadata."
                    ),
                    "ground_truth_keywords": ["intent", "severity", "queue", "sla"],
                },
                {
                    "step_id": f"{task_id}-s3",
                    "name": "Core Reasoning & Policy Synthesis",
                    "category_hint": complex_category,
                    "expected_output_tokens": 460,
                    "prompt": (
                        f"[{domain}] Perform step-by-step cross-referenced evaluation for '{title}'. "
                        f"Address {complex_focus}. Justify control trade-offs, identify exceptions, "
                        f"and produce an auditable board-level mitigation recommendation."
                    ),
                    "ground_truth_keywords": ["controls", "mitigation", "compliance", "recommendation"],
                },
            ]

            # Add Step 4 (Normalized Schema Formatting) on 35 of 50 tasks -> 185 total steps
            if task_idx % 3 != 0:
                steps.append(
                    {
                        "step_id": f"{task_id}-s4",
                        "name": "Audit Schema JSON Formatting",
                        "category_hint": StepCategory.FORMATTING.value,
                        "expected_output_tokens": 190,
                        "prompt": (
                            f"[{domain}] Format the finalized decision record, extracted fields, "
                            f"and audit trace for '{title}' into normalized JSON schema v2.1."
                        ),
                        "ground_truth_keywords": ["schema", "json", "normalized", "audit_trail"],
                    }
                )

            tasks.append(
                {
                    "task_id": task_id,
                    "domain": domain,
                    "title": title,
                    "monthly_volume": 25_000 + (task_idx * 1_500),
                    "budget_usd": 0.03,
                    "steps": steps,
                }
            )
            task_idx += 1

    return {
        "dataset_name": "Enterprise Multi-Step Agent Workflow Feasibility Suite v1.0",
        "version": "1.0.0",
        "task_count": len(tasks),
        "total_steps": sum(len(t["steps"]) for t in tasks),
        "tasks": tasks,
    }


def dataset_path() -> Path:
    return resolve_repo_root() / "eval" / "dataset.json"


def ensure_dataset(path: Path | None = None) -> Path:
    target = path or dataset_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        data = build_50_task_dataset()
        target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return target


def load_dataset(path: Path | None = None) -> dict[str, Any]:
    target = ensure_dataset(path)
    return json.loads(target.read_text(encoding="utf-8"))
