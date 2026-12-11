# Fovea design

## Catalog settings

`/settings` is an operator tool, not a dashboard. The page owns one task: check whether a local digiKam catalog is readable.

### Visual system

- Warm paper ground with a white working surface and charcoal text.
- Cobalt for the primary action; amber marks the page edge and local-tool context.
- System typography, one dominant heading, one primary action, and one status region.
- Status stays directly below the form and uses text plus color so failure and success are not color-only.

### Interaction and states

- Default: ready state with an explicit read-only explanation and a native file picker on macOS, with manual path entry as a fallback.
- Working: the form submits synchronously to the local service.
- Success: readable state with schema, catalog version, and safe counts.
- Failure: categorized message with a concrete next step; the submitted path is never echoed.
- Keyboard focus, semantic labels, live status announcements, and a narrow mobile layout are required.

### Boundaries

The page does not persist settings, expose album or media paths, provide analysis controls, or support remote access. New controls must not dilute the single connection-check task.
