# Builds the blind skill-selection prompts of docs/v2.7.0/activation.md.
# Usage (from this folder): python build_prompts.py <SKILL.md> [new] [selection-set.md|holdout-set.md] [prefix]
# `new` reads new_description.txt (the candidate description) as a second variant.
import json, random, sys, re
old = re.search(r"^description: (.*)$", open(sys.argv[1], encoding="utf-8").read(), re.M).group(1)
new = open("new_description.txt", encoding="utf-8").read().strip() if len(sys.argv) > 2 else None
others = {
 "qa-test-case-generation": "Generate professional, non-duplicated manual QA test cases from requirements, BRDs, user stories, acceptance criteria, spreadsheets, mockups and live prototype URLs. Lists assumptions and unclear requirements. Output is ready for Excel, Google Sheets or a test management tool.",
 "qa-testcase-skill": "Turn a PRD or user story into structured test cases (positive, negative, boundary, security) with an Excel-ready CSV and a coverage report.",
 "test-plan-generation": "Create an IEEE 829-style test plan: scope, strategy, risk analysis, requirements traceability matrix, schedule and estimates.",
 "unit-test-generator": "Write unit tests for source code using the project's test framework.",
 "playwright-e2e": "Write, run and debug Playwright end-to-end browser tests.",
 "api-test-skill": "Design API test cases (positive, negative, boundary), generate a Postman collection, run it with Newman and report defects.",
 "functional-test-executor": "Execute Azure DevOps Test Plans test cases through Playwright, capture evidence and publish test runs and results.",
 "code-review": "Review code changes for bugs.",
}
for variant, desc in (("old", old), ("new", new)):
    if desc is None: continue
    for seed in (1, 2):
        items = [("functional-test-designer", desc), *others.items()]
        random.Random(seed).shuffle(items)
        skills = "\n".join(f"- {n}: {d}" for n, d in items)
        open((sys.argv[4] if len(sys.argv) > 4 else "prompt") + f"-{variant}-{seed}.md", "w", encoding="utf-8").write(open(sys.argv[3] if len(sys.argv) > 3 else "selection-set.md", encoding="utf-8").read().replace("{{SKILLS}}", skills))
print("built")
