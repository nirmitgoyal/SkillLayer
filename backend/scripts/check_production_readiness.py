from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from onyx.configs.production_readiness import build_full_production_readiness_report
from onyx.configs.production_readiness import ProductionReadinessIssue
from onyx.configs.production_readiness import ProductionReadinessReport


def _issue_to_json(issue: ProductionReadinessIssue) -> dict[str, object]:
    return {
        "category": issue.category.value,
        "env_names": list(issue.env_names),
        "message": issue.message,
    }


def report_to_json_dict(report: ProductionReadinessReport) -> dict[str, object]:
    return {
        "ready": report.is_ready,
        "full_production_selected": report.full_production_selected,
        "issue_count": len(report.issues),
        "issues": [_issue_to_json(issue) for issue in report.issues],
    }


def render_report_as_text(report: ProductionReadinessReport) -> str:
    status = "PASS" if report.is_ready else "FAIL"
    full_production_selected = "yes" if report.full_production_selected else "no"
    lines: list[str] = [
        f"Production readiness: {status}",
        f"Full production selected: {full_production_selected}",
    ]
    if report.is_ready:
        lines.append("No readiness issues found.")
        return "\n".join(lines) + "\n"

    lines.append("Issues:")
    lines.extend([f"- {issue.render()}" for issue in report.issues])
    return "\n".join(lines) + "\n"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Check SkillLayer Heroku Private Space production readiness without "
            "printing credential values."
        )
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="emit_json",
        help="Render the readiness report as JSON.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = build_full_production_readiness_report(require_full_production=True)
        if args.emit_json:
            print(json.dumps(report_to_json_dict(report), sort_keys=True))
        else:
            print(render_report_as_text(report), end="")
        return 0 if report.is_ready else 1
    except Exception:
        print(
            "Production readiness check failed unexpectedly; secret values omitted.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
