# Flexible Grade Calculator

Opinionated but flexible grade calculator driven by JSON configs. Define the
grading categories for any class (weights, drop policies, replacements, future
predictions) and the script will produce your current standing, a projection,
and the score needed on a remaining component to hit a target overall.

## Features
- Weighted grade book with per-category `items` (average of percentages) or
  `points` (sum of earned/possible) modes
- Optional "drop the lowest _k_" policy per category
- Mix of completed work, future/predicted scores, and arbitrary point tokens
  (raw numbers, `"earned/possible"` strings, or percents)
- Replacement rules (e.g., replace the lower midterm with the final exam)
- Target solver to figure out what you need on an upcoming component
- No third-party dependencies; works anywhere Python 3.9+ is available

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
python grade_calc_flex.py --config examples/stat410.json --explain
python grade_calc_flex.py --config examples/stat410.json --target 90 --solve-for Final
```

Example output:

```
=== CURRENT STANDING (completed only; weights renormalized) ===
Used weight: 40.00%
Overall: 83.25%
  Midterm 1: 57.0
  Quizzes: 79.17

=== PROJECTED OVERALL (includes items_future; renormalized) ===
Used weight: 100.00%
Projected overall: 92.38%

=== TARGET ANALYSIS ===
To reach 90.00%, required average in 'Final' ≈ 87.00%
```

## Configuration Format

Configs live in JSON files under `examples/` (see `examples/stat410.json`,
`examples/sample_config.json`, `examples/class_config_example_*.json`). The
high-level structure is:

```json
{
  "categories": [
    {
      "name": "Quizzes",
      "weight": 20,
      "average_mode": "items",
      "drop_lowest": 2,
      "out_of": 10,
      "items_done": [9, 10, 8, 10],
      "items_future": [10, 9, "8/10"]
    }
    // ...more categories
  ],
  "replacement_rules": [
    {
      "type": "replace_lower_of",
      "from": ["Midterm 1", "Midterm 2"],
      "with": "Final"
    }
  ]
}
```

### Category fields
- `name`: Label shown in the breakdown.
- `weight`: Percent (e.g., `20` -> 20%) of the overall grade.
- `average_mode`: `"items"` averages category percentages; `"points"` sums
  earned/possible before converting to a percentage.
- `drop_lowest`: How many lowest items to drop (after converting to percents).
- `out_of`: Default denominator for plain numbers. When `null`, numbers are
  interpreted as percentages unless written as `"earned/possible"`.
- `items_done` / `items_future`: Lists of tokens. Tokens can be:
  - numbers (ints/floats) interpreted in the context of `out_of`
  - strings like `"85/100"`
  - strings/ints representing percentages when `out_of` is omitted

When `items_future` contains predictions, they participate in the projected
overall calculation and target solver, but not the "current" standing.

### Replacement rules
The current implementation supports a single rule type:

| `type`              | Description |
|---------------------|-------------|
| `replace_lower_of`  | Compare the categories in `from`. If the `with`
category has a higher score, replace the lowest `from` score with it. |

You can chain multiple rules if needed.

## Target Solver
Provide both `--target` and `--solve-for <category name>` to find the minimum
percentage needed in that category to reach the desired overall score. The
solver treats the category as a single value in `[0,100]` and scans in 0.01
increments, so the reported requirement is conservative.

## Repository layout
- `grade_calc_flex.py`: CLI entry point.
- `examples/`: Ready-to-run sample configs you can copy from.
- `prev/`: Earlier experimental scripts kept for posterity.

## Contributing
The script uses only the standard library. If you add new features:
1. Keep configs backwards-compatible whenever possible.
2. Add/adjust example configs to demonstrate new capabilities.
3. Run `python grade_calc_flex.py --config examples/<example>.json --explain`
   to ensure the output still looks reasonable.

Issues and pull requests are welcome!
