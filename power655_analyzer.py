"""
Power 6/55 Lottery Analyzer
Fetches latest data from GitHub and generates top 5 recommended number sets.
No LLM required - pure statistical analysis.

Usage: python power655_analyzer.py
"""

import json
import math
import urllib.request
import ssl
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations

DATA_URL = "https://raw.githubusercontent.com/vietvudanh/vietlott-data/main/data/power655.jsonl"
NUM_RANGE = range(1, 56)  # 1-55
PICK_COUNT = 6


def fetch_data():
    """Download the JSONL data from GitHub."""
    print("Fetching data from GitHub...")
    ctx = ssl.create_default_context()
    req = urllib.request.Request(DATA_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, context=ctx) as resp:
        raw = resp.read().decode("utf-8")
    draws = []
    for line in raw.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        draws.append({
            "date": row["date"],
            "id": row["id"],
            "main": sorted(row["result"][:6]),
            "special": row["result"][6] if len(row["result"]) > 6 else None,
            "all_numbers": row["result"][:6],  # main numbers only for analysis
        })
    draws.sort(key=lambda d: d["date"])
    print(f"  Loaded {len(draws)} draws ({draws[0]['date']} to {draws[-1]['date']})")
    return draws


def get_all_numbers(draws):
    """Flatten all main numbers from draws."""
    nums = []
    for d in draws:
        nums.extend(d["main"])
    return nums


def recent_draws(draws, days):
    """Filter draws within the last N days from the most recent draw."""
    if not draws:
        return []
    latest = datetime.strptime(draws[-1]["date"], "%Y-%m-%d")
    cutoff = latest - timedelta(days=days)
    return [d for d in draws if datetime.strptime(d["date"], "%Y-%m-%d") >= cutoff]


# ─── STRATEGY SCORERS ───────────────────────────────────────────────


def score_hot_30(num, freq_30):
    """Hot numbers in last 30 days."""
    return freq_30.get(num, 0)


def score_hot_60(num, freq_60):
    """Hot numbers in last 60 days."""
    return freq_60.get(num, 0)


def score_trending(num, freq_30, freq_prior60, n_draws_30, n_draws_prior60):
    """Numbers trending up (30d rate vs prior-60d rate, non-overlapping)."""
    rate_30 = freq_30.get(num, 0) / max(n_draws_30, 1)
    rate_prior = freq_prior60.get(num, 0) / max(n_draws_prior60, 1)
    if rate_prior == 0:
        baseline = 1 / max(n_draws_prior60, 1)
        return (rate_30 - baseline) / baseline if rate_30 > 0 else 0
    return (rate_30 - rate_prior) / rate_prior


def score_overdue(num, days_since):
    """Numbers overdue for appearance."""
    return days_since.get(num, 0)


def score_alltime(num, freq_all):
    """All-time frequency score."""
    return freq_all.get(num, 0)


def compute_pair_scores(recent):
    """Find pairs with statistically unusual co-occurrence (z >= 2)."""
    pair_count = Counter()
    for d in recent:
        for pair in combinations(sorted(d["main"]), 2):
            pair_count[pair] += 1
    n = len(recent)
    if n == 0:
        return pair_count, {}
    # Probability of a specific pair in one draw: C(53,4)/C(55,6) = 6*5/(55*54)
    p = (6 * 5) / (55 * 54)
    mu = n * p
    sigma = math.sqrt(n * p * (1 - p))
    significant = {}
    if sigma > 0:
        for pair, cnt in pair_count.items():
            z = (cnt - mu) / sigma
            if z >= 2.0:
                significant[pair] = z
    return pair_count, significant


# ─── SET QUALITY CHECKS ─────────────────────────────────────────────


def range_coverage(nums):
    """Score how well the set covers different ranges (1-11, 12-22, 23-33, 34-44, 45-55)."""
    ranges = [0] * 5
    for n in nums:
        ranges[(n - 1) // 11] += 1
    filled = sum(1 for r in ranges if r > 0)
    # Penalize if any range has > 3 numbers
    penalty = sum(max(0, r - 2) for r in ranges)
    return filled - penalty * 0.5


def odd_even_balance(nums):
    """Score odd/even balance. Best = 3:3, acceptable = 4:2 or 2:4."""
    odds = sum(1 for n in nums if n % 2 == 1)
    evens = PICK_COUNT - odds
    diff = abs(odds - evens)
    return max(0, 3 - diff)  # 3 for perfect, 2 for 4:2, 0 for 6:0


def sum_score(nums):
    """Score based on sum being near the expected average (~168)."""
    s = sum(nums)
    target = 168
    deviation = abs(s - target)
    if deviation < 30:
        return 3
    if deviation < 50:
        return 2
    if deviation < 70:
        return 1
    return 0


# ─── COMPOSITE SCORING ──────────────────────────────────────────────


def compute_number_scores(draws):
    """Compute a composite score for each number 1-55."""
    today = datetime.strptime(draws[-1]["date"], "%Y-%m-%d")

    # Frequency counters
    all_nums = get_all_numbers(draws)
    freq_all = Counter(all_nums)

    draws_30 = recent_draws(draws, 30)
    draws_60 = recent_draws(draws, 60)
    draws_90 = recent_draws(draws, 90)

    freq_30 = Counter(get_all_numbers(draws_30))
    freq_60 = Counter(get_all_numbers(draws_60))
    freq_90 = Counter(get_all_numbers(draws_90))

    # Prior 60 days = days 31-90 (non-overlapping with last 30)
    latest = datetime.strptime(draws[-1]["date"], "%Y-%m-%d")
    cutoff_30 = latest - timedelta(days=30)
    cutoff_90 = latest - timedelta(days=90)
    draws_prior60 = [d for d in draws
                     if cutoff_90 <= datetime.strptime(d["date"], "%Y-%m-%d") < cutoff_30]
    freq_prior60 = Counter(get_all_numbers(draws_prior60))

    # Days since last appearance
    last_seen = {}
    for d in draws:
        dt = datetime.strptime(d["date"], "%Y-%m-%d")
        for n in d["main"]:
            last_seen[n] = dt
    # Cap overdue at 2x the max observed gap to avoid phantom scores
    max_gap = max(((today - dt).days for dt in last_seen.values()), default=90)
    overdue_cap = max_gap * 2
    days_since = {}
    for n in NUM_RANGE:
        if n in last_seen:
            days_since[n] = (today - last_seen[n]).days
        else:
            days_since[n] = overdue_cap

    # Normalize helpers
    def norm(vals):
        mx = max(vals.values()) if vals else 1
        mn = min(vals.values()) if vals else 0
        span = mx - mn if mx != mn else 1
        return {k: (v - mn) / span for k, v in vals.items()}

    n_hot30 = norm({n: score_hot_30(n, freq_30) for n in NUM_RANGE})
    n_hot60 = norm({n: score_hot_60(n, freq_60) for n in NUM_RANGE})
    n_draws_30 = len(draws_30)
    n_draws_prior60 = len(draws_prior60)
    n_trend = norm({n: score_trending(n, freq_30, freq_prior60, n_draws_30, n_draws_prior60) for n in NUM_RANGE})
    n_overdue = norm({n: score_overdue(n, days_since) for n in NUM_RANGE})
    n_alltime = norm({n: score_alltime(n, freq_all) for n in NUM_RANGE})

    # Pair analysis from last 90 calendar days with z-score filtering
    draws_pair = recent_draws(draws, 90)
    pair_scores, significant_pairs = compute_pair_scores(draws_pair)
    n_pair_draws = len(draws_pair)
    pair_per_num = Counter()
    for (a, b), z in significant_pairs.items():
        pair_per_num[a] += z
        pair_per_num[b] += z
    n_pairs = norm(dict(pair_per_num)) if pair_per_num else {n: 0 for n in NUM_RANGE}

    return {
        "hot30": n_hot30,
        "hot60": n_hot60,
        "trend": n_trend,
        "overdue": n_overdue,
        "alltime": n_alltime,
        "pairs": n_pairs,
        "pair_counts": pair_scores,
        "significant_pairs": significant_pairs,
        "n_pair_draws": n_pair_draws,
        "days_since": days_since,
        "freq_30": freq_30,
        "freq_90": freq_90,
        "last_draw_main": sorted(draws[-1]["main"]),
    }


def generate_set(scores, weights, exclude_sets=None, pool_size=20):
    """Generate a 6-number set using weighted scoring, with quality filters."""
    exclude_sets = exclude_sets or []
    significant_pairs = scores.get("significant_pairs", {})

    composite = {}
    for n in NUM_RANGE:
        composite[n] = sum(
            weights.get(k, 0) * scores[k].get(n, 0)
            for k in weights
            if k not in ("pair_counts", "significant_pairs")
        )

    # Sort by composite score descending
    ranked = sorted(NUM_RANGE, key=lambda n: composite[n], reverse=True)

    # Greedy pick with quality constraints
    best_set = None
    best_quality = -999

    # Try combinations of top candidates
    top_pool = ranked[:pool_size]
    for combo in combinations(top_pool, PICK_COUNT):
        combo_sorted = tuple(sorted(combo))
        if combo_sorted in exclude_sets:
            continue

        # Overlap penalty: discourage sets too similar to already-picked sets
        overlap_penalty = 0
        for used in exclude_sets:
            overlap = len(set(combo_sorted) & set(used))
            if overlap >= 3:
                overlap_penalty += (overlap - 2) * 2

        # Pair-affinity bonus: only reward statistically significant pairs (z >= 2)
        pair_bonus = 0
        pair_weight = weights.get("pairs", 0)
        if pair_weight > 0:
            for pair in combinations(combo_sorted, 2):
                z = significant_pairs.get(pair, 0)
                if z > 0:
                    pair_bonus += z
            pair_bonus *= pair_weight * 0.3

        quality = (
            sum(composite[n] for n in combo)
            + range_coverage(combo) * 2
            + odd_even_balance(combo) * 1.5
            + sum_score(combo) * 1
            + pair_bonus
            - overlap_penalty
        )
        if quality > best_quality:
            best_quality = quality
            best_set = combo_sorted

    return best_set, best_quality


# ─── STRATEGIES ──────────────────────────────────────────────────────

STRATEGIES = [
    {
        "name": "Hot + Trending + Pairs",
        "desc": "Recent hot numbers with rising momentum + co-occurrence",
        "weights": {"hot30": 3, "trend": 2, "pairs": 2, "hot60": 1},
    },
    {
        "name": "Multi-Period Hot",
        "desc": "High frequency across 30d, 60d, and all-time periods",
        "weights": {"hot30": 2, "hot60": 2, "alltime": 1, "trend": 1},
    },
    {
        "name": "Hot + Cold Mix",
        "desc": "Blend of hot recent + overdue numbers",
        "weights": {"hot30": 2, "overdue": 3, "trend": 1},
    },
    {
        "name": "Overdue + Trending",
        "desc": "Focus on overdue numbers showing signs of return",
        "weights": {"overdue": 3, "trend": 2, "hot60": 1},
    },
    {
        "name": "Balanced All-Signals",
        "desc": "Equal weight to all analytical signals",
        "weights": {"hot30": 1.5, "hot60": 1, "trend": 1.5, "overdue": 1, "alltime": 0.5, "pairs": 1},
    },
]


def generate_top_5_sets(draws):
    """Generate 5 diverse, high-quality sets using different strategy blends."""
    scores = compute_number_scores(draws)

    used_sets = set()
    results = []

    for strat in STRATEGIES:
        # Use larger pool for overdue-heavy strategies so cold numbers aren't cut
        overdue_w = strat["weights"].get("overdue", 0)
        pool_size = 28 if overdue_w >= 2 else 20
        s, quality = generate_set(scores, strat["weights"], exclude_sets=used_sets, pool_size=pool_size)
        if s is None:
            # Fallback: just take top-scored
            composite = {}
            for n in NUM_RANGE:
                composite[n] = sum(
                    strat["weights"].get(k, 0) * scores[k].get(n, 0)
                    for k in strat["weights"]
                )
            ranked = sorted(NUM_RANGE, key=lambda n: composite[n], reverse=True)
            s = tuple(sorted(ranked[:PICK_COUNT]))

        used_sets.add(s)
        results.append({
            "set": s,
            "quality": quality,
            "strategy": strat["name"],
            "description": strat["desc"],
        })

    return results, scores


# ─── ROLLING BACKTEST ────────────────────────────────────────────────


def _fast_pick(scores, weights):
    """Greedy top-6 pick by composite score (fast, for backtest use)."""
    composite = {}
    for n in NUM_RANGE:
        composite[n] = sum(
            weights.get(k, 0) * scores[k].get(n, 0)
            for k in weights
            if k not in ("pair_counts", "significant_pairs")
        )
    ranked = sorted(NUM_RANGE, key=lambda n: composite[n], reverse=True)
    return tuple(sorted(ranked[:PICK_COUNT]))


def rolling_backtest(draws, n_test=100):
    """Backtest each strategy over the last n_test draws.

    For each test draw, use all prior draws to generate one set per strategy
    (greedy top-6), then count how many numbers matched the actual draw.
    Returns per-strategy stats: avg matches, match distribution, and a
    random baseline for comparison.
    """
    import random

    if len(draws) < n_test + 90:
        n_test = max(1, len(draws) - 90)

    print(f"\n  Running backtest over last {n_test} draws...")

    strat_matches = {s["name"]: [] for s in STRATEGIES}
    random_matches = []

    for idx, i in enumerate(range(len(draws) - n_test, len(draws))):
        history = draws[:i]
        actual = set(draws[i]["main"])

        if len(history) < 30:
            continue

        scores = compute_number_scores(history)

        for strat in STRATEGIES:
            s = _fast_pick(scores, strat["weights"])
            hits = len(set(s) & actual)
            strat_matches[strat["name"]].append(hits)

        rand_set = set(random.sample(range(1, 56), PICK_COUNT))
        random_matches.append(len(rand_set & actual))

        if (idx + 1) % 25 == 0:
            print(f"    ... {idx + 1}/{n_test} draws tested")

    return strat_matches, random_matches


def print_backtest(strat_matches, random_matches):
    """Print backtest results."""
    print("\n" + "=" * 70)
    print("  ROLLING BACKTEST RESULTS")
    print("=" * 70)

    def summarize(matches):
        if not matches:
            return 0, {}
        avg = sum(matches) / len(matches)
        dist = Counter(matches)
        return avg, dist

    # Expected matches for random: E = 6 * 6/55 ≈ 0.6545
    r_avg, r_dist = summarize(random_matches)
    print(f"\n  {'Strategy':<28} {'Avg Hits':>9}  {'n':>5}  Match Distribution")
    print(f"  {'-'*28} {'-'*9}  {'-'*5}  {'-'*30}")

    for strat in STRATEGIES:
        matches = strat_matches[strat["name"]]
        avg, dist = summarize(matches)
        dist_str = "  ".join(f"{k}:{v}" for k, v in sorted(dist.items()))
        print(f"  {strat['name']:<28} {avg:>9.3f}  {len(matches):>5}  {dist_str}")

    dist_str = "  ".join(f"{k}:{v}" for k, v in sorted(r_dist.items()))
    print(f"  {'Random Baseline':<28} {r_avg:>9.3f}  {len(random_matches):>5}  {dist_str}")

    print(f"\n  (Expected random avg: {6 * 6 / 55:.3f} hits per draw)")
    print()


def print_report(draws, results, scores):
    """Print the analysis report."""
    latest = draws[-1]
    print()
    print("=" * 70)
    print("  POWER 6/55 ANALYSIS REPORT")
    print(f"  Data up to: {latest['date']} (Draw #{latest['id']})")
    print(f"  Analysis run: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 70)

    # Latest draw
    print(f"\n  Last draw: {latest['main']}  (special: {latest['special']})")

    # Top 10 hot numbers (30 days)
    print("\n  --- Top 10 Hot Numbers (Last 30 Days) ---")
    hot = scores["freq_30"].most_common(10)
    for num, cnt in hot:
        print(f"    #{num:<3} appeared {cnt}x")

    # Top 10 overdue
    print("\n  --- Top 10 Overdue Numbers ---")
    overdue = sorted(scores["days_since"].items(), key=lambda x: x[1], reverse=True)[:10]
    for num, days in overdue:
        print(f"    #{num:<3} last seen {days} days ago")

    # Recommended sets
    print("\n" + "=" * 70)
    print("  TOP 5 RECOMMENDED SETS")
    print("=" * 70)

    for i, r in enumerate(results, 1):
        nums = r["set"]
        s = sum(nums)
        odds = sum(1 for n in nums if n % 2 == 1)
        evens = PICK_COUNT - odds
        ranges_hit = len(set((n - 1) // 11 for n in nums))
        repeats = len(set(nums) & set(scores["last_draw_main"]))

        print(f"\n  Set #{i}: {list(nums)}")
        print(f"    Strategy : {r['strategy']}")
        print(f"    Rationale: {r['description']}")
        print(f"    Sum={s}  Odd/Even={odds}/{evens}  Ranges={ranges_hit}/5  Repeats={repeats}")

    print("\n" + "=" * 70)
    print("  DISCLAIMER: Lottery is random. No method guarantees a win.")
    print("  These sets are optimized for statistical coverage, not prediction.")
    print("=" * 70)
    print()


def main():
    draws = fetch_data()
    strat_matches, random_matches = rolling_backtest(draws)
    print_backtest(strat_matches, random_matches)
    results, scores = generate_top_5_sets(draws)
    print_report(draws, results, scores)


if __name__ == "__main__":
    main()
