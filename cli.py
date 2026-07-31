#!/usr/bin/env python3
"""
Resume Intelligence System — CLI
Checks a resume (.pdf or .docx) for ATS-friendliness and prints a scored report.

Usage:
    python cli.py resume.pdf
    python cli.py resume.docx --jd job_description.txt
    python cli.py resume.pdf --jd job_description.txt --json report.json
"""

import argparse
import json
import sys
from pathlib import Path

from core.extractor import extract
from core.scorer import analyze_resume

LEVEL_ICON = {"good": "[OK]", "warning": "[!]", "critical": "[X]"}

RESET = "\033[0m"
COLORS = {
    "good": "\033[92m",
    "warning": "\033[93m",
    "critical": "\033[91m",
    "bold": "\033[1m",
    "header": "\033[96m",
}


def _c(text, key):
    if sys.stdout.isatty():
        return f"{COLORS[key]}{text}{RESET}"
    return text


def print_report(report: dict, resume_path: str):
    width = 72
    print("=" * width)
    print(_c(f" RESUME INTELLIGENCE REPORT — {Path(resume_path).name}", "bold"))
    print("=" * width)
    print(f"\nOverall ATS-Friendliness Score: "
          f"{_c(str(report['overall_score']) + ' / 100', 'bold')}"
          f"   Grade: {_c(report['grade'], 'bold')}")
    print(f"Critical issues: {report['critical_count']}   "
          f"Warnings: {report['warning_count']}\n")

    for cat_key, cat in report["categories"].items():
        header = f"{cat['label']}  —  {cat['score']}/100  (weight {int(cat['weight']*100)}%)"
        print(_c(header, "header"))
        print("-" * len(header))
        for f in cat["findings"]:
            icon = LEVEL_ICON[f["level"]]
            print(f"  {_c(icon, f['level'])} {f['message']}")
        print()

    print("=" * width)
    if report["critical_count"] == 0 and report["warning_count"] == 0:
        print(_c("No issues found — this resume looks well optimized!", "good"))
    else:
        print("Priority fixes:")
        for label, msg in report["critical_issues"][:5]:
            print(f"  {_c('[X]', 'critical')} ({label}) {msg}")
        if not report["critical_issues"]:
            for label, msg in report["warnings"][:5]:
                print(f"  {_c('[!]', 'warning')} ({label}) {msg}")
    print("=" * width)


def main():
    parser = argparse.ArgumentParser(description="Resume ATS-friendliness checker")
    parser.add_argument("resume", help="Path to resume file (.pdf or .docx)")
    parser.add_argument("--jd", help="Path to a job description text file (optional)", default=None)
    parser.add_argument("--json", help="Write the full report as JSON to this path", default=None)
    args = parser.parse_args()

    resume_path = Path(args.resume)
    if not resume_path.exists():
        print(f"Error: file not found: {resume_path}", file=sys.stderr)
        sys.exit(1)

    job_description = ""
    if args.jd:
        jd_path = Path(args.jd)
        if not jd_path.exists():
            print(f"Error: job description file not found: {jd_path}", file=sys.stderr)
            sys.exit(1)
        job_description = jd_path.read_text(errors="ignore")

    try:
        extraction = extract(str(resume_path))
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    report = analyze_resume(extraction, job_description)
    print_report(report, str(resume_path))

    if args.json:
        with open(args.json, "w") as f:
            json.dump(report, f, indent=2)
        print(f"\nFull JSON report written to {args.json}")


if __name__ == "__main__":
    main()
