# Open the graph

The quickest way is the [published graph](https://www.desmos.com/calculator/4jzkzljn1f). The steps below load the local copy.

Run `npm start` from the project root after installing dependencies as described in the [README](../README.md). On this Mac the executable `DesMaps.command` runs that command in its own directory. This opens the public calculator in a fresh browser profile. Closing the temporary browser ends the session.

## Import into a browser you control

1. Open a **new blank** [Desmos Graphing Calculator](https://www.desmos.com/calculator) tab on desktop. A state import replaces the current graph.
2. Inspect the short [file picker](import.js). Run it in the developer console of that tab if you are comfortable running it. The code reads only the file you choose and calls `Calc.setState`. Never bypass browser paste protections. The launcher is an alternative.
3. Select [graph-state.json](graph-state.json) and close developer tools. Leave the expression list visible. The sheet fits itself to the window and its viewport is locked. Clear **Lock Viewport** under Graph Settings, More Options if you want to zoom.
4. Click Run. If the browser paused animations, allow playback or use Step. Save in your own account if desired.

The JSON is self-contained graph content. No local web server, Python, plugin, API key or background route process is needed after import. The calculator itself needs internet access to load. The file picker depends on the current site exposing Calc. The [expression manifest](expressions.txt) is for inspection. It is not a pasteable replacement for the state because it omits styling and folder settings.
