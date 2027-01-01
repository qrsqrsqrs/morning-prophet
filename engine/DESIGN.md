# DESIGN.md: how The Morning Prophet is built

This guide is for a coding AI that has been asked to restyle the newspaper. Read it before changing anything. The goal is to change the look without breaking the build, the automatic fitting, or the self-contained single-file output.

## Overview

The paper is **one square sheet, 1890 × 1890 px** (printed as 50 × 50 cm), rendered as a single HTML file with everything embedded: fonts, paper texture, photos and videos. It opens offline in any browser and scales down to fit the window.

Three parts:

| File | Role |
|---|---|
| `engine/build.py` | Reads `issue.json`, validates it, embeds local media as base64 data URIs, computes the reading time, and injects the JSON into the template. Python 3.8+, standard library only. |
| `engine/template.html` | The whole design: CSS, embedded fonts, SVG engravings, and JavaScript that renders the page from the JSON and fits text to the layout. |
| `engine/animate.py` | Optional. Turns a still photo into a 7-second "living photo" loop (needs ffmpeg, Pillow, numpy). |

Build: `python3 engine/build.py path/to/issue.json -o path/to/gazeta.html`

`build.py` replaces the literal marker `/*ISSUE_JSON*/` inside `<script type="application/json" id="issue">` with the prepared JSON (every `<` escaped as `\u003c`). **Keep that marker and that script tag.**

## issue.json schema

Only `paper.title`, `lead` and 2–8 `stories` are required. Unknown fields are ignored by the template but still count toward the word count, so avoid adding text fields you do not render.

```json
{
  "paper": {
    "title": "The Morning Prophet",   // required
    "date": "2027-01-01",             // YYYY-MM-DD, default today; drives the date line and moon phase
    "issue": "1",                      // shown as "Issue No. 1"
    "over": "The Daily Edition",       // italic line above the title
    "motto": "...",                    // small caps line under the title
    "city": "Published in ...",        // left ear, under the emblem
    "price": "Price: one cup of coffee",
    "stamp": "Fresh edition",          // red rotated stamp, top right
    "emblem": "raven",                 // raven|key|candle|hourglass|skull|eye|bat|rose|coffee|hand
    "sample": "Sample: ...",           // red marker, samples only
    "reading": "6 min"                 // set by build.py, do not write
  },
  "briefs":  [ {"label": "...", "value": "...", "note": "..."} ],          // max 7
  "lead": {
    "kicker": "Exclusive", "over": "...",
    "headline": ["line 1", "line 2", "line 3"],   // 1–3 lines; with 3 lines the middle one is gothic
    "side": "vertical text beside the photo",
    "deck": "...", "body": ["paragraph", "..."],
    "media": {"src": "media/a.jpg", "caption": "...", "focus": "50% 40%", "type": "video", "poster": "...", "alt": "..."},
    "author": "...", "source": "...", "url": "https://..."
  },
  "stories": [                                   // 2–8; index 0,2 left rail, 1,3 right rail, 4–7 bottom row
    {"tag": "Sky", "headline": "..." , "deck": "...", "body": ["..."],
     "media": {...}, "chart": {...}, "style": "plain|ink|goth|box",
     "source": "...", "url": "https://...", "author": "..."}
  ],
  "charts":  [ {...} ],                          // max 4, strip under the main area
  "notices": [ {"art": "key", "title": "...", "text": "..."} ],   // max 4, bottom right
  "footer":  [ "short phrase", "..." ]           // max 8
}
```

Chart object: `type` (`line`, `columns`, `bars`), `title`, `note`, `source`, `labels`, `values` or `series` (line only, max 3), `unit`, `highlight` (label of the bar drawn in black).

`body` is a list of paragraphs (a string split on blank lines also works). No markup is interpreted; text is HTML-escaped.

Limits enforced by `build.py`: reading time over 10 minutes is an error (200 words per minute); body length ranges produce warnings; media must be jpg, png, webp, gif, mp4 or webm, at most 20 MB, and must live next to `issue.json` or in a subfolder.

## template.html structure

Order in the file:

1. `<head>`: `<style>` with `@font-face` rules (fonts embedded as base64 woff2), the `:root` variables, all CSS, and the paper texture (a base64 JPEG set as `#sheet` background).
2. `<body>`: `<div id="desk"><div id="sheet"></div></div>`, the JSON script, then the rendering script.

The rendering script fills `#sheet` with this DOM (classes are the styling hooks):

```
#sheet
└─ .frame                      double border
   ├─ .corner ×4               SVG corner ornaments
   ├─ .stamp                   optional red stamp
   ├─ header.mast              .ear (emblem + city) | .title (.over, h1, .motto) | .ear (moon + phase)
   ├─ .date                    issue number, sample marker, date, reading time, price
   ├─ .briefs > .brief         up to 7 boxes (every 3rd is inverted)
   ├─ main.main                .rail (stories 1,3) | section.lead | .rail (stories 2,4)
   │   └─ .lead                .kick (kicker + over), .hl lines, .pic (figure + .side), .deck, .by, .copy
   ├─ section.numbers > .chart charts strip
   ├─ section.bottom           stories 5–8 + aside.ads > .ad notices
   └─ footer.foot
```

Inside a story (`article.story`): `.tag`, `h2` (lines as `div.fit`), optional `.deck`, `figure` > `.shot` (`img` or `video` + `span.live` "living photo") + `figcaption`, or `.chart`, `.by` byline, `.copy` (paragraphs, first letter as SVG drop cap `.cap`).

Script sections, in order: helpers → engravings (`ART`, `moon`, `cap`, ornaments) → text helpers (drop caps, `media`, `byline`, `chart`, `story`) → layout (builds the HTML above) → charts (SVG drawing, tooltips) → fitting.

## CSS variables and fonts

```css
:root{
  --ink:#1b1510;    /* main ink */
  --ink2:#54483a;   /* secondary text */
  --paper:#e5d6b4;  /* paper colour, also used inside SVG engravings */
  --red:#8c1d18;    /* stamp and sample marker */
  --S:1890px;       /* sheet size */
  --wood:"Gz Wood","Roboto Serif",Georgia,serif;   /* heavy condensed display: headlines, briefs */
  --goth:"Gz Goth","Gz Wood",serif;               /* blackletter: title, gothic headlines, notices */
  --text:"Gz Text","Old Standard TT",Georgia,serif;/* body text, italics */
}
```

- **Gz Wood** = Roboto Serif (variable, weight 100–900, width 50–150%). The fitting code changes `font-variation-settings: "wdth"` to stretch headline letters, so keep a variable-width font if you replace it, or headlines will only shrink.
- **Gz Goth** = a blackletter face. **Gz Text** = Old Standard TT. Licenses are in `engine/licenses/` (SIL OFL); keep them if you keep the fonts.
- Fonts are split by `unicode-range` (Latin and Cyrillic subsets). Keep both if the paper may be written in Russian.
- Photos are made vintage by CSS: `.shot img,.shot video{filter:grayscale(1) contrast(1.28) brightness(1.16) sepia(.3)}` plus a halftone overlay in `.shot:after`.
- Page background outside the sheet: `#15110d` with a radial gradient. Print rules: `@page{size:500mm 500mm}`.

Hard-coded colours that do not use variables: the fold lines and aged edges (`#sheet:before/after`), the column rule and chart colours in JS (`#1b1510`, `#8f7f66`, `#1b151033`), and `#e5d6b4` inside SVG engravings and chart dots. If you change `--paper` or `--ink`, update these too.

## JavaScript behaviour to preserve

- **Fitting** (`fit`): every headline line is scaled to fill its width; body text is scaled between 9 and 15 px; if text is short, photos and charts grow (`grow`) and empty space gets an ornament; if text is too long even at 9 px it is cut and reported.
- **Report**: problems go to `window.GAZETA` and `document.documentElement.dataset.report` as JSON; `data-ready="1"` marks the end of layout. Messages: "no room for text", "little text, empty space filled with a drawing", "text too long, words cut: N", "does not fit, shorten it". Keep this mechanism; the skill uses it to check issues.
- **Scaling**: `view()` scales `#sheet` to the window width.
- **Media**: a video (by `type: "video"` or extension) autoplays muted and looped and gets the "living photo" label. `focus` becomes `object-position`.
- **Security**: all text is escaped with `esc`; URLs are allowed only if they start with http(s), data: or are relative paths. Keep this when changing markup.
- **Language**: `<html lang="en">`, dates and numbers use `en-US`. The drop-cap and hyphenation code also handles Cyrillic.

## Safe restyling workflow

1. Copy the engine folder before editing.
2. Change colours, fonts, borders and ornaments in CSS first; avoid renaming classes, because the JS selects them.
3. If you change the layout structure, keep the element heights the fitting code assumes (fixed heights on `.mast`, `.briefs`, `.numbers`, `.bottom`, figures) or re-check overflow.
4. Keep the sheet square unless you also change `--S`, the `view()` divisor (1890), the viewport meta and the print size.
5. Keep the output a single file: embed new fonts or images as data URIs.
6. Rebuild the sample and check:
   ```
   python3 engine/build.py engine/example/issue.json -o engine/example/gazeta.html
   google-chrome --headless --virtual-time-budget=8000 --dump-dom "file://$PWD/engine/example/gazeta.html" | grep -o 'data-report="[^"]*"'
   google-chrome --headless --window-size=1890,1890 --screenshot=preview.png "file://$PWD/engine/example/gazeta.html"
   ```
   The build must print no `ERROR`, and `data-report` should be `[]`. Look at the screenshot.
7. Do not change `build.py` validation unless the new design really needs different limits.
