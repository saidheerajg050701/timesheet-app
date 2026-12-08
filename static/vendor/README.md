# Vendored front-end libraries

Saved inside the project so the app works offline (B.2). There is no JavaScript build step.

| Library | Version | Files | Source |
|---|---|---|---|
| Bootstrap | 5.3.8 | `bootstrap/bootstrap.min.css`, `bootstrap/bootstrap.bundle.min.js` | https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/ |
| HTMX | 2.0.11 | `htmx/htmx.min.js` | https://cdn.jsdelivr.net/npm/htmx.org@2.0.11/dist/ |
| Chart.js | 4.5.1 | `chartjs/chart.umd.min.js` | https://cdn.jsdelivr.net/npm/chart.js@4.5.1/dist/ |
| Inter (font) | 4.1 | `inter/InterVariable.woff2`, `inter/LICENSE.txt` | https://cdn.jsdelivr.net/gh/rsms/inter@v4.1/docs/font-files/InterVariable.woff2 |
| Lucide (icons) | 0.460.0 | `lucide/sprite.svg`, `lucide/LICENSE` | https://cdn.jsdelivr.net/npm/lucide-static@0.460.0/icons/ |

Licences: Bootstrap, HTMX and Chart.js are MIT. **Inter** is under the SIL Open Font License 1.1
(`inter/LICENSE.txt`); it is loaded by the `@font-face` rule in `static/css/tokens.css`.
**Lucide** is under the ISC licence (`lucide/LICENSE`).

`lucide/sprite.svg` holds only the icons the app uses, one `<symbol id="i-<name>">` each, built
from the files `icons/<name>.svg` of the lucide-static package (the shapes copied unchanged).
Pages show an icon with `{% include "includes/icon.html" with name="<name>" only %}`. To add an
icon: download its `.svg` from the source above, add a `<symbol>` with its shapes to the sprite
(keep the list in alphabetical order), and it appears on the style guide page (`/styleguide/`).

To upgrade a library, download the new files to the same paths and update this table.
