# ranked.md - the template (all sections required, in this order)

```
# Осборн-ниша: <lane> (<date>)
Inputs: <files read> | Constraints: <YT_STOP, missing atom files, stale compare files> | lane hits / window videos / n_channels / n_hit_channels, independent_units (intersections rows or a bundle card; say provisional) | validator: exit 0 (cards: N)

## 1. Asks
| Ask (from the user's message) | Answer | Why |
Only requests of the user's message that break an owner_rule or need an unmeasurable number; "no asks" when there are none. Constraints (absent atoms, output folder, YT_STOP) go in the header, not here.

## 2. Channel-ops filter
Ideas dropped by the filter, one line each with the failed test (weekly by one person / owner rules / templated / testable).

## 3. Ranked rules
| # | Idea | Lenses | Card id | Impact 1-10 | Ease to test 1-10 | Evidence 1-10 | Score | Signal (file/leaf, n) | What could be wrong |
- Score = impact x ease x evidence. Print the rubric and "How each number was set" under the table. The full-range rule applies to Impact and Ease; when every Evidence is capped at 3-4 (hit group under 30) say so instead of stretching it.
- **Impact** = round(|gap| in percentage points / 2), capped at 10 (a 20-point gap scores 10). Flat, unknown, confounded (one channel, a premiere artefact) or pointing against the idea = 3.
- **Ease** scores the cheapest test that can discriminate (not a test already run): 9 testable now on stored atoms inside the lane; 7 testable on stored atoms across lanes (say which); 5 needs one new atom; 2 needs an experiment on the owner's own channel.
- **Evidence** (inside the caps): start from the hit group's N: under 10 = 2, 10-19 = 3, 20-29 = 4, 30 or more = 6; +1 if a second independent source shows the same gap (another lane or another channel set; two files derived from the same `atoms_meta` rows are ONE source); +1 if the gap survives leave-one-channel-out; then apply the caps (N < 30 or independent_units < 2 caps at 4; a single source caps at 6); never above 10. An idea with no two-group rate gap (concentration, twin check, track count) gets its two groups defined in one line under the table (e.g. top channels vs the rest) and Impact/Evidence are scored from that gap and from the smaller group's N.

## 3b. Cautions (not ranked)
Bundle and concentration cards (`osborn: none`): one line each - what the caution is, which card, which evidence. They are not scored: a caution would outscore every idea.

## 4. Fused concepts
Ideas that several lenses reach (list the lenses). A single-lens idea stays in section 3.

## 5. Rejected but interesting
| Idea | Rule broken (card id) or filter failed | Why interesting |

## 6. Lens log
| Lens | Questions asked | Answered | UNKNOWN (-> data-needs row) |

## 7. Lens answers
One line per question: `A: ... [file/leaf, n]` or `UNKNOWN: needs <atom> (-> B<row>)`.
```
