# Spec: 020-mobile-bidi-polish

## R1
`#pos` must not wrap at 390px (`white-space:nowrap`). Header stays one row; `#title` may shrink/ellipsis.

## R2
`.mact .spdc` is `position:fixed; bottom:62px; left:8px` and covers dialogue. It must never overlap content: put it in the bottom bar, or add enough bottom padding/margin on the scrolling text so the pill does not cover lines.

## R3
Scene time ranges next to Persian titles must be isolated: wrap in `<bdi dir="ltr">` (or unicode-bidi:isolate) plus a separating space or «·». Apply in the text-column scene label (render.js ~217, currently `<small dir="ltr">` only), gallery scene headers if time is shown, and the drawer scene list (drawer.js `buildScenes`). If gallery/drawer do not yet show time, add it when `sc.time` is present and not `-`.

## R4
`.vstale .who::after` («صدا کهنه») is 11px accent with no pill. Make it readable: at least ~12px, sufficient contrast on the paper background, pill style aligned with the line header, not floating loose.

## R5
Mobile gallery batch row (b00, b01, …) is clipped on the left. Make `.gtools` (or its parent) horizontally scrollable: overflow-x:auto, no wrap, padding at both ends; scroll-snap optional. shell.css `.gtools` already has overflow-x:auto — if still clipped, fix the parent (gallery page overflow / flex).

## R6
Per-image ⋯ menu (`data-pact="more"`, filled from `imgMenuHtml` in versions.js) must include useful actions, reusing existing handlers (do not duplicate logic): «کنار بگذار/برگردان», «آرشیو کردن این نسخه», «آرشیو این تصویر», «کپی پرامپت تصویر», «کپی شناسه (IMG…)». versions.js is ~635 lines; if adding would approach 700, put new menu code in a small new module and add it to ENGINE.txt (never list rodo/, AGENTS.md, CLAUDE.md, .agents/).

## Limits
JS < 700, Python ~600. Do not take screenshots. Browser tests for visible behavior where practical (nowrap is hard; menu items and time bdi are testable).
