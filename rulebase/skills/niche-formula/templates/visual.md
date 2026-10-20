# Visual — fill in this order

Sources: pack modules `visual`, `season` (scene), `positioning`; portrait `visual` block (frames coverage `portrait.coverage.frames`,
auto-frames `coverage.autoframes`; counts of videos; share = coverage / `coverage.meta`, say "coverage <x> of <meta> videos (<share>%), pilot-sized" when the share is below 10 %).

1. **Kind:** still | subtle loop | slideshow. A card first; else `portrait.visual.visual_kind_top` (n) or `static_share`; if only
   `static_proxy_share` exists, write "static proxy (3 auto-frames)"; a card that only gives a loop length does not set the kind; none -> `still`, labelled `(kind default, not a rule)` and listed under Gaps (never "subtle loop" by default).
2. **Loop length** (only for a loop): card, else `portrait.visual.loop_s_median` ("pilot rows only"); else gap plus one
   `default, not a rule` value.
3. **Scene.** ONE named scene for THIS video, in one line. A season wrap is a scene (take it from the season / visual cards of the
   requested tag, e.g. "Christmas 1950 at the Grand Hotel"). Never one loop for a whole channel: say how this scene differs from the
   channel's earlier ones (a gap if there are none to compare).
4. **Cover prompt** (follows the `visual` cards; a `thumbnail` lever is not applied to the cover) (16:9, stylised, not photoreal people): the scene, light, 2-3 objects, palette words from `portrait.thumbnail.palette_top`
   when it exists. No real people, no other people's characters, no foreign watermark, no brand or artist names, no text on screen unless a card says so.
5. **Loop prompt** (only for a loop): "from the cover still, locked camera, only subtle motion (named: flame, steam, curtain ...), seamless <N> s".
6. A still video has no loop job (say so in a bullet).

Bullet shapes:
- `- Kind: subtle loop (portrait.visual.visual_kind_top, pilot rows n=8; static proxy 0.72 over 3 auto-frames) [R-visual-0002, portrait.visual.visual_kind_top]`
- `- Scene: an autumn kitchen evening, one candle, warm window light [R-visual-0004]`
