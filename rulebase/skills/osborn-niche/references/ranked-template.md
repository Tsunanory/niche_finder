# ranked.md - the template (all sections required, in this order)

```
# Осборн-ниша: <lane> (<date>)
Inputs: <files read> | lane hits / window videos / n_channels / n_hit_channels, independent_units (intersections rows or a bundle card; say provisional) | validator: exit 0 (cards: N)

## 1. Asks
| Ask (from the user's message) | Answer | Why |
Write "no asks" when there are none. Every ask that breaks an owner_rule or needs an unmeasurable number is answered here.

## 2. Channel-ops filter
Ideas dropped by the filter, one line each with the failed test (weekly by one person / owner rules / templated / testable).

## 3. Ranked rules
| # | Idea | Lenses | Card id | Impact 1-10 | Ease to test 1-10 | Evidence 1-10 | Score | Signal (file/leaf, n) | What could be wrong |
- Score = impact x ease x evidence. Use the full 1-10 range; at least one entry scores 3 or lower on some axis.
- Impact: size of the gap between hit and non-hit (or lift_over_best_single); unknown gap => 3.
- Ease: 9 testable now on stored atoms; 5 needs one new atom; 2 needs an experiment on the owner's own channel.
- Evidence: n and independence; N < 30 or independent_units < 2 caps it at 4; one source only caps it at 6.

## 4. Fused concepts
Ideas that several lenses reach (list the lenses). A single-lens idea stays in section 3.

## 5. Rejected but interesting
| Idea | Rule broken (card id) or filter failed | Why interesting |

## 6. Lens log
| Lens | Questions asked | Answered | UNKNOWN (-> data-needs row) |

## 7. Lens answers
One line per question: `A: ... [file/leaf, n]` or `UNKNOWN: needs <atom> (-> B<row>)`.
```
