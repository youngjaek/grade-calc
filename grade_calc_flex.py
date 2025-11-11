#!/usr/bin/env python3
import argparse
import json
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any

# ---------- Helpers ----------

def is_number(x):
    return isinstance(x, (int, float))

def to_float(x) -> float:
    return float(x)

def parse_token_to_pair(tok, default_out_of: Optional[float]) -> Tuple[float, float]:
    """
    Parse a score token to (earned, possible).
      - number (int/float) with default_out_of set: treat as points out of default_out_of
      - number (int/float) with no default_out_of: treat as percentage -> (tok, 100)
      - 'a/b' fraction: (a, b)
      - string number with default_out_of set: if 0 <= val <= default_out_of -> (val, default_out_of)
      - string number with no default_out_of: percentage -> (val, 100)
    """
    if is_number(tok):
        val = float(tok)
        if default_out_of is not None and 0.0 <= val <= default_out_of:
            return (val, float(default_out_of))
        else:
            return (val, 100.0)

    s = str(tok).strip()
    if "/" in s:
        a, b = s.split("/", 1)
        e = float(a); p = float(b)
        if p <= 0:
            raise SystemExit("Denominator must be > 0")
        return (e, p)
    # plain number string
    val = float(s)
    if default_out_of is not None and 0.0 <= val <= default_out_of:
        return (val, float(default_out_of))
    return (val, 100.0)

def percent_from_pair(pair: Tuple[float, float]) -> float:
    e, p = pair
    if p <= 0:
        return 0.0
    return (e / p) * 100.0

def drop_lowest_by_percent(pairs: List[Tuple[float, float]], k: int) -> List[Tuple[float, float]]:
    if k <= 0:
        return pairs[:]
    if k >= len(pairs):
        return []
    # sort by percentage, ascending
    with_perc = [(percent_from_pair(t), t) for t in pairs]
    with_perc.sort(key=lambda x: x[0])
    kept = [t for (_, t) in with_perc[k:]]
    return kept

def avg_items_mode(pairs: List[Tuple[float, float]], drop_k: int) -> Optional[float]:
    kept = drop_lowest_by_percent(pairs, drop_k)
    if not kept:
        return None
    percs = [percent_from_pair(t) for t in kept]
    return sum(percs) / len(percs)

def avg_points_mode(pairs: List[Tuple[float, float]], drop_k: int) -> Optional[float]:
    kept = drop_lowest_by_percent(pairs, drop_k)
    if not kept:
        return None
    e_sum = sum(t[0] for t in kept)
    p_sum = sum(t[1] for t in kept)
    if p_sum <= 0:
        return None
    return (e_sum / p_sum) * 100.0

def renormalize_and_sum(components: List[Tuple[float, Optional[float]]]) -> Tuple[float, float]:
    present = [(w, v) for (w, v) in components if v is not None]
    total_w = sum(w for (w, _) in present)
    if total_w <= 1e-12:
        return 0.0, 0.0
    scale = 1.0 / total_w
    overall = sum((w * scale) * v for (w, v) in present)
    return overall, total_w

# ---------- Data Model ----------

@dataclass
class Category:
    name: str
    weight: float           # in percent (e.g., 20 for 20%)
    average_mode: str = "items"  # "items" or "points"
    drop_lowest: int = 0
    out_of: Optional[float] = None
    items_done: List[Any] = field(default_factory=list)   # tokens (numbers, 'a/b', or percent)
    items_future: List[Any] = field(default_factory=list) # tokens (numbers, 'a/b', or percent)

    def to_pairs(self, use_future: bool) -> List[Tuple[float, float]]:
        tokens = list(self.items_done) + (list(self.items_future) if use_future else [])
        return [parse_token_to_pair(t, self.out_of) for t in tokens]

    def average(self, use_future: bool) -> Optional[float]:
        pairs = self.to_pairs(use_future=use_future)
        if self.average_mode == "points":
            return avg_points_mode(pairs, self.drop_lowest)
        else:
            return avg_items_mode(pairs, self.drop_lowest)

@dataclass
class ReplacementRule:
    # Example: {"type":"replace_lower_of", "from":["Midterm 1","Midterm 2"], "with":"Final"}
    type: str
    from_list: List[str] = field(default_factory=list)
    with_name: Optional[str] = None

    @staticmethod
    def from_json(d: Dict[str, Any]) -> "ReplacementRule":
        t = d.get("type", "")
        if t != "replace_lower_of":
            raise SystemExit(f"Unsupported replacement rule type: {t}")
        return ReplacementRule(type=t, from_list=d.get("from", []), with_name=d.get("with"))

# ---------- Core Compute ----------

def apply_replacement_rules(scores: Dict[str, Optional[float]], rules: List[ReplacementRule]) -> Dict[str, Optional[float]]:
    eff = dict(scores)
    for r in rules:
        if r.type == "replace_lower_of":
            with_val = eff.get(r.with_name)
            # only apply if "with" has a value
            if with_val is None:
                continue
            # gather candidate values
            candidates = [(name, eff.get(name)) for name in r.from_list if name in eff]
            # need both name and value
            candidates = [(n, v) for (n, v) in candidates if v is not None]
            if len(candidates) < 2:
                # need at least two to find a lower
                continue
            # find the currently lower one
            lower_name, lower_val = min(candidates, key=lambda x: x[1])
            if with_val > lower_val:
                eff[lower_name] = with_val
        else:
            raise SystemExit(f"Unknown rule type: {r.type}")
    return eff

def compute_overall(categories: List[Category], use_future: bool, rules: List[ReplacementRule]) -> Tuple[float, float, Dict[str, Optional[float]]]:
    # category raw scores
    raw_scores: Dict[str, Optional[float]] = {}
    weights: Dict[str, float] = {}
    for c in categories:
        raw_scores[c.name] = c.average(use_future=use_future)
        weights[c.name] = c.weight / 100.0  # convert to 0..1

    # effective scores after replacement
    eff_scores = apply_replacement_rules(raw_scores, rules)

    # renormalized weighted sum using present categories only
    pairs = [(weights[name], eff_scores[name]) for name in weights]
    overall, used_weight = renormalize_and_sum(pairs)

    return overall, used_weight, eff_scores

# ---------- Target Solver ----------

def solve_required_for_target(categories: List[Category], rules: List[ReplacementRule],
                              target: float, solve_for: str) -> Optional[float]:
    """
    Solve for the minimal percentage needed in category 'solve_for' to reach 'target' overall,
    assuming all other category averages (with future items included) are as given.
    We treat 'solve_for' as a single scalar average we can vary from 0..100.
    The category still participates in replacement rules if it is the 'with' category or a 'from' category.
    """
    names = [c.name for c in categories]
    if solve_for not in names:
        return None

    # Precompute relevant structures
    weights = {c.name: c.weight / 100.0 for c in categories}

    # For other categories, compute fixed averages (with future included)
    fixed_scores = {}
    for c in categories:
        if c.name == solve_for:  # we will vary this
            fixed_scores[c.name] = None
        else:
            fixed_scores[c.name] = c.average(use_future=True)

    def overall_with_x(x: float) -> Optional[float]:
        # x is 0..100 for the chosen category
        local_scores = dict(fixed_scores)
        local_scores[solve_for] = x
        eff = apply_replacement_rules(local_scores, rules)
        overall, used_w = renormalize_and_sum([(weights[n], eff[n]) for n in weights])
        if used_w <= 1e-12:
            return None
        return overall

    # scan from 0..100 in 0.01 steps
    curr = 0.0
    best = None
    while curr <= 100.0001:
        ov = overall_with_x(curr)
        if ov is not None and ov + 1e-9 >= target:
            best = curr
            break
        curr += 0.01
    return best

# ---------- IO & Main ----------

def load_config(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def build_model(cfg: Dict[str, Any]) -> Tuple[List[Category], List[ReplacementRule]]:
    cats_cfg = cfg.get("categories", [])
    if not isinstance(cats_cfg, list) or not cats_cfg:
        raise SystemExit("Config must include a non-empty 'categories' list.")

    categories: List[Category] = []
    for d in cats_cfg:
        categories.append(Category(
            name=d["name"],
            weight=float(d["weight"]),
            average_mode=d.get("average_mode", "items"),
            drop_lowest=int(d.get("drop_lowest", 0)),
            out_of=float(d["out_of"]) if d.get("out_of") is not None else None,
            items_done=d.get("items_done", []),
            items_future=d.get("items_future", []),
        ))

    rules_cfg = cfg.get("replacement_rules", [])
    rules: List[ReplacementRule] = [ReplacementRule.from_json(r) for r in rules_cfg]

    return categories, rules

def main():
    ap = argparse.ArgumentParser(description="Flexible grade calculator for arbitrary classes via JSON config.")
    ap.add_argument("--config", required=True, help="Path to JSON config describing categories, weights, drops, etc.")
    ap.add_argument("--target", type=float, help="Optional target overall percentage (0..100).")
    ap.add_argument("--solve-for", type=str, help="Category name to solve required percentage for (e.g., 'Final').")
    ap.add_argument("--explain", action="store_true", help="Verbose breakdown.")
    args = ap.parse_args()

    cfg = load_config(args.config)
    categories, rules = build_model(cfg)

    # CURRENT (completed items only)
    curr_overall, curr_used_w, curr_scores = compute_overall(categories, use_future=False, rules=rules)
    # PROJECTED (include future items/predictions)
    proj_overall, proj_used_w, proj_scores = compute_overall(categories, use_future=True, rules=rules)

    print("=== CURRENT STANDING (completed only; weights renormalized) ===")
    print(f"Used weight: {curr_used_w*100:.2f}%")
    print(f"Overall: {curr_overall:.2f}%")
    if args.explain:
        for c in categories:
            print(f"  {c.name}: {curr_scores[c.name] if curr_scores[c.name] is not None else '—'}")

    print("\n=== PROJECTED OVERALL (includes items_future; renormalized) ===")
    print(f"Used weight: {proj_used_w*100:.2f}%")
    print(f"Projected overall: {proj_overall:.2f}%")
    if args.explain:
        for c in categories:
            print(f"  {c.name}: {proj_scores[c.name] if proj_scores[c.name] is not None else '—'}")

    if args.target is not None and args.solve_for is not None:
        need = solve_required_for_target(categories, rules, args.target, args.solve_for)
        print("\n=== TARGET ANALYSIS ===")
        if need is None:
            print(f"Cannot solve for '{args.solve_for}' (category not found or no usable weights).")
        else:
            print(f"To reach {args.target:.2f}%, required average in '{args.solve_for}' ≈ {need:.2f}%")

if __name__ == "__main__":
    main()
