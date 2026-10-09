# T2 scoring review notes

## Bugs found and fixes

- `phrase_words` returned stop words again when every phrase token was filtered by its `or words` fallback. RED: `test_part_scores.py:164`, `AssertionError: Lists differ: ['music', 'mix'] != []`. Fix: return the filtered token list directly. For an empty list, `funnel_rows` now treats every result as not on-topic, so the tail cannot create a false size.
- `chance` could sum rounded binomial terms to a value above one. RED: `test_part_scores.py:102`, `AssertionError: 1.0000000000000002 != 1.0` for `chance(18, 1, 0.97)`. That could suppress a default-threshold flag because luck exceeded `ARCH_CHANCE = 1.0`. Fix: clamp the computed probability to `[0, 1]`.
- `funnel_rows` treated empty content-word lists as matches for present titles. With a 40-ID padded result where only the first video existed, the 39 missing IDs looked like padding and produced a false core size of 1. RED: `test_part_scores.py:342`, `AssertionError: 1 is not None`. Fix: require non-empty words before marking a hit; `holds_words` itself is unchanged.
- `funnel_rows` omitted qualified videos with a views counter from `views_n` and `views_sum` when `published_at` was `None`, even though only age-based ratio and `video_views.age` require a publication date. RED: `test_part_scores.py:290`, `AssertionError: 0 != 1`. Fix: count raw views before checking the publication date; skip only the ratio and `video_views` row when age is unavailable.
- `funnel_rows` estimated a sampled core from partial video metadata: missing IDs had no text and were treated as padding, even though their topic status was unknown. RED: `test_part_scores.py:396`, `AssertionError: 6 is not None`. Fix: call `topic_end` for a sampled result set only when every ID has text metadata. An exhausted set still uses its known `len(got)` size.

## Signature and behavior changes

- Function signatures are unchanged.
- `phrase_words` now returns an empty list when every token is a stop word or shorter than three characters.
- Sampled `funnel_rows` cannot estimate a core when any returned video lacks text metadata. Exhausted sets still use the full result count.
- Qualified rows count raw views when publication time is missing; age ratios and `video_views` still require a publication time.
- `chance` always returns a value in `[0, 1]` despite floating-point rounding.

## Spec example numbers

- All section 5 examples reproduce: `hurdy gurdy` computes to `3.136842105263` → **3.14**; the noisy phrase computes to `0.503869325838` → **0.50**; two scored videos produce **1.00**.
- Section 11.8 additionally mentions **0.52** without input data, so that separate example cannot be checked.

## Self-review checklist

- ✅ `chance` stays finite and in `[0, 1]` for every `n ≤ 50`, every `k`, and `p` values 0.01, 0.08, 0.5, 0.9, 0.97, 0.99, and 1.0. A regression test also verifies the default flag at `p = 0.97`.
- ✅ `key_score` rises with more views and falls with more videos per day. The `typical/4` floor caps the low-rate bonus at ×2. The high-rate penalty can exceed ×2 and is bounded below by the score's 0.1 minimum clamp.
- ✅ `funnel_rows`: empty `found_by` returns no rows; missing IDs are counted as `live_or_bad` and cannot create a sampled size; `published_at=None` keeps raw view counts but no ratio or `video_views` row.
- ✅ `holds_words` uses substring matching. False positives include phrase `rap` matching text `grape`, and phrase `art` matching text `party`. This behavior is retained for statistics only.
- Runtime limit: tests ran locally on Python 3.14.7. `python3.12` is absent from `PATH`; Python 3.12 runtime behavior was not verified here.

## Open questions

- Section 11.8 mentions 0.52 without inputs; the section 5 examples are reproduced from their stated inputs.
- A fresh anomaly found by a probe that is later omitted after a stopped channel check still participates in the `1/k` share denominator. Stored rows can therefore sum to less than one for that channel. This follows the literal share rule; no change was made.
