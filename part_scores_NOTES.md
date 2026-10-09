# T2 scoring review notes

## Bugs found

- `phrase_words` returned stop words again when every phrase token was filtered by its `or words` fallback. RED: `test_part_scores.py:164`, `AssertionError: Lists differ: ['music', 'mix'] != []`. This violated the rule to drop stop words and tokens shorter than three characters. Fix: return the filtered token list directly. With no tokens, `holds_words` remains vacuously true and `topic_end` sees the whole tail as hits, so it does not invent an on-topic size. The added test confirms that behavior.

## Signature and behavior changes

- None.

## Spec example numbers

- Pending final calculation.

## Self-review checklist

- `chance` numerical range: pending.
- `key_score` monotonicity and rate cap: pending.
- `funnel_rows` empty `found_by`, missing video ids, and `published_at=None`: pending.
- `holds_words` substring false positives: pending.

## Open questions

- None identified yet.
