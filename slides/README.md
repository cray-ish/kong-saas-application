# Slides

The TripNest × Kong deck: 34 hand-drawn slides, one Excalidraw frame each. Every act has a card (the stakeholder's
problem), then an animated "In motion" scene: requests flow as dots, the problem plays out, and one click later Kong
steps in and fixes it. A "Plugins" slide follows: each plugin the act adds, where it runs and how TripNest uses it, one
click per row. Act 3 does this twice, first for identity (with two slides on how it works), then for partners.

```bash
make slides        # serve and present → http://127.0.0.1:8765/presenter.html
make slides-build  # regenerate slides.excalidraw from build.py
```

| File | What it is |
|---|---|
| `slides.excalidraw` | The deck. Open it on excalidraw.com to edit; each slide is a frame named `NN Title`. |
| `build.py` | Generates the deck (layout, colors, speaker notes). Standard library only. |
| `presenter.html` | Plays the deck offline: build-up steps that draw themselves, fades, speaker notes. |
| `vendor/` | rough.js and the Excalidraw fonts, so nothing loads from the internet on stage. |

## Presenting

| Key | Action |
|---|---|
| → Space PageDown, click | next build-up step, then next slide |
| ← PageUp Backspace | back |
| `5` Enter | jump to slide 5 |
| F | fullscreen |
| S | speaker notes window (notes, next-step preview, timer). Its buttons drive the main window |
| O | overview of all slides |
| B | black screen |
| M | animations on / off (they play by default, even if the OS asks for reduced motion) |

The URL keeps your place (`#10.3` = slide 10, step 3), so a reload doesn't lose it.

## Editing

Two ways, pick one per change:

- **In Excalidraw**: open `slides.excalidraw` on excalidraw.com, edit, and save over the same file. The open
  presenter reloads it within 2 seconds. `build.py` then refuses to overwrite your edits unless you pass `--force`.
- **In code**: change `build.py` and run `make slides-build`. Best for anything repeated across slides.

Two kinds of `customData` drive the presenter, and Excalidraw keeps both when you edit:

- `customData.step` on an element: the click on which it appears (none or 0 = with the slide). Elements you add in
  Excalidraw have no step, so they appear with the slide.
- `customData.notes` on a frame: the speaker notes.

The "In motion" scenes use a few more keys, all documented at the top of `presenter.html`:

- `until`: the element disappears from that step on, so a "problem" can be swapped for its "fix".
- `pulse`: the element glows over a step range (an overloaded service).
- `flow`: request dots stream along a line or arrow over a step range. Dots can carry labels, change as they pass
  Kong (`changeAtX`, e.g. a redacted passport), stop at `blockX` (all or a `blockRatio` share) and pop badges such
  as `429`. Slides start mid-stream, so tracks are already busy when the slide appears.
- `delay`: within a build step, appear this many ms later (routes popping into Kong one by one).

Licenses: rough.js (MIT); Excalifont, Nunito and Cascadia Code (SIL Open Font License), taken from the
`@excalidraw/excalidraw` 0.18.0 package.
