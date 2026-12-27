# DesMaps maintenance

Keep routing inside the portable native calculator state. The demo may only install a state and inspect readiness. Browser tests may choose inputs, invoke native actions, read results and capture frames. Keep reference solvers separate from the shipped graph and loader.

1. Edit the compiler or drawing code under `runtime/`. Rebuild with `npm run build`.
2. Validate with `npm test`. Check the native route, detour and search screenshots in `docs/`.
3. Record results and failures in `STATUS.md`. Treat the public calculator state format as version-sensitive. A passing Python test alone cannot verify the calculator.

Keep the cached OpenStreetMap attribution and license beside derivative data. Never silently refresh the network or publish a graph. Review new entrances, access restrictions, viewport and physical path numbers when source data changes.
