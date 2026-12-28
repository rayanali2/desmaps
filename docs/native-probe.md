# Desmos feasibility probe

Run `npm run probe` from the root with the browser dependency installed. This starts a fresh, signed-out Chrome tab on the [public calculator](https://www.desmos.com/calculator), builds a small state, reads it back with `Calc.getState()`, reloads that returned object with `Calc.setState()`, clicks two native action icons and the origin on the graph, and starts the native ticker. See the [captured state](probe-state.json) and [observations](probe-results.json).

The [Actions guide](https://help.desmos.com/hc/en-us/articles/4407725009165-Actions) describes account settings for authoring actions. In this test, loading a state containing Actions worked in an unsigned tab. The interface does not necessarily offer the same authoring options in every account. [Lists](https://help.desmos.com/hc/en-us/articles/4407889068557-Lists) and [supported functions](https://help.desmos.com/hc/en-us/articles/212235786-Supported-Functions) informed the probe.

## Observed formulas

| Calculator LaTeX | Observation |
| --- | --- |
| `L=[1,3,5]`, `c=L[1]` | First index returns 1 |
| `H=L[[3,1]]` | [5,1] in that order |
| `M=[i^2\operatorname{for}i=[1...3]]` | [1,4,9] |
| `d=\min(L)` | 1 |
| `S=\operatorname{sort}(L,-L)` | [5,3,1] |
| `L\to L+1` | A single click replaces the list with [2,4,6] |
| `a\to b,b\to a` | [1,2] becomes [2,1]. Both right sides read the previous state |
| `(0,0)` with `clickableInfo.enabled=true` and `latex` set to `p\to 1` | A real mouse click sets p from 0 to 1 |
| `A=\left\{p<3:p\to p+1\right\}` | Ticker handler A with minimum step 40 ms reaches 3. It remains 3 after 300 ms |

The application uses the same conditional mechanism. A terminal transition sets run flag r to zero. The ticker remains armed so Run works again. Its condition prevents further transitions. Manual clicks work while paused. The app also uses clickable filled polygons, a parametric list for paths and centered point labels via `hidden:true, showLabel:true`. `\operatorname{width}` and `\operatorname{height}` return the paper size in pixels and drive label, point and stroke sizes. They worked in Chrome 159 on 28 December 2026 and are not in the linked function list. The layout check compares them with the reported paper size. The integration suite clicks map coordinates and checks the resulting calculator values.

## Viewport lock

`graph.userLockedViewport: true` is the serialized form of Graph Settings → More Options → Lock Viewport. It survived `setState`, `getState` and a save to the public graph. While set, wheel, Control + wheel and drag input left the bounds unchanged, the zoom and home buttons disappeared, and clicks, the ticker and window resizing still worked. The key was observed in Chrome 159 on 28 December 2026 and is not a documented format. The layout check covers it.

## Compatibility boundary

The [API documentation](https://www.desmos.com/api/v1.13/docs/index.html) specifies an API key for embeds. The [changelog](https://www.desmos.com/api/changelog) listed 1.12 as stable and 1.13 as pending stabilization at review. This project uses the actual calculator site. It neither self-hosts Desmos nor needs an embedding key. The site exposed a Calc object with the documented state methods and expression analysis. The presence of that global and the JSON serialization format are observations, not a stable interface guarantee. The site returned version 11 with backmigration metadata. The compiler supplies version 11, viewport, expressions and ticker. All emitted expression IDs must survive import and have error-free analysis in the tested site. Re-run the browser suite after calculator updates.
