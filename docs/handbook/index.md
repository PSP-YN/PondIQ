# PondIQ documentation hub

> Product, engineering, deployment, pilot, and business documentation.

PondIQ is an early-stage freshwater hatchery operations and oxygen-safety platform. This handbook is the source of truth for what exists, what is simulated, what must be validated, and the proposed path to a responsible commercial product.

## Start here

| Audience | Read this |
|---|---|
| Judges and reviewers | [Product and evidence brief](../investors/product-and-evidence-brief.md), [pitch deck outline](../investors/pitch-deck-outline.md) |
| Investors and incubators | [Startup and commercialisation plan](../business/startup-and-commercialisation-plan.md), [financial model template](../business/financial-model-template.md), [enterprise scale playbook](../business/enterprise-scale-playbook.md) |
| Developers | [Developer and deployment guide](../guides/developer-and-deployment.md) |
| Engineers and hardware partners | [Technology and systems roadmap](../engineering/technology-roadmap.md), [API reference](../engineering/api-reference.md), [data dictionary](../engineering/data-dictionary.md) |
| Product and design teams | [Product requirements and UX principles](../product/product-requirements.md) |
| Hatchery operators | [Pilot protocol](../business/pilot-protocol.md), [pilot scorecard](../pilot-scorecard.md), and [production readiness](../production-readiness.md) |
| System overview | [Architecture](../architecture.md) |

## Repository layout

The repository uses GitHub Pages with `docs/` as its publishing directory. Therefore, some executable website files intentionally live inside `docs/`:

- `docs/index.html`, `docs/assets/`: public landing site.
- `docs/app/`: browser operations application.
- `docs/simulator/`: browser-based synthetic simulator.
- `docs/handbook/`, `docs/guides/`, `docs/engineering/`, `docs/product/`, `docs/business/`, `docs/investors/`: written documentation.

Do not move the published HTML or assets without updating the GitHub Pages publishing configuration and testing all routes. Backend, firmware, tests, and tooling remain in their own top-level directories.

## Truth and evidence policy

1. Distinguish implemented software, simulated data, bench hardware, and field-validated capabilities.
2. Never describe simulator readings as farm telemetry.
3. Never claim measured savings, reduced mortality, improved survival, predictive accuracy, or paying customers without documented evidence.
4. Mark assumptions and forecasts as assumptions; include calculation method and date.
5. Treat automated aeration as safety-critical. Live control requires qualified engineering review, site-specific limits, physical feedback, and supervised commissioning.

## Current maturity

**Current stage: engineering prototype / hackathon demonstration.** Authentication, tenant-membership foundations, device credential lifecycle, safety-rule validation, and CI checks have been implemented in the engineering branch. This is not yet a commercially audited multi-tenant service or a field-proven control product.

See [production readiness](../production-readiness.md) for the detailed status and blockers.
