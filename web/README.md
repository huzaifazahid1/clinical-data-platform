The page. Plain HTML, CSS and JavaScript modules, served by the API. Everything works offline.

| Folder | Holds |
|---|---|
| `css/`, `js/` | Styles and scripts |
| `vendor/` | Three.js 0.188.0, GSAP 3.15.1 and ScrollTrigger, saved locally |
| `fonts/` | Schibsted Grotesk and Spline Sans Mono |

Load Three.js with an import map: `"three": "./vendor/three.module.js"`. It loads `three.core.js` by itself, so keep the two files together.
