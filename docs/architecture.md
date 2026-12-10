# Application architecture and configuration

See [baseline and findings](baseline.md) for verification and [library and playback](library-and-playback.md) for data contracts.

```mermaid
flowchart LR
    Browser["Browser · Jinja pages and JavaScript"]
    Flask["Flask · home and music blueprints"]
    MediaServer["Inherited Apache · media alias and autoindex"]
    Files["Filesystem · source media"]
    Derived["Static assets · catalog and artwork cache"]
    Browser -->|HTML, metadata, static assets| Flask
    Browser -->|Track bytes and downloads| MediaServer
    Flask -->|Scan and parse| Files
    MediaServer -->|Serve| Files
    Flask -->|Read and regenerate| Derived
```

## Backend and routes

[main.py](../flask_app/main.py) constructs one Flask app at import time and registers the home, music, PDF and video blueprints. The music blueprint is mounted at `/music`. Jinja renders HTML. Flask's default static endpoint serves the checkout's `static/` directory. The browser player fetches metadata separately from audio files.

| Request | Owner and behavior |
| --- | --- |
| `GET /` | Renders the Media Libraries links and collapsed Latest Media sections without scanning media. |
| `GET /latest-media/<library>` | Returns up to ten entries with `text` and `href`, ordered by folder modification time. Supported libraries are `movies`, `tv`, `music`, and `sheets`. Unknown libraries return 404 and scan failures return 503. |
| `GET /search` | Global Search reads a private index snapshot and renders grouped or paginated results. Parameters are `q`, `type` and `page`. |
| `GET /music/search` | Jinja table shell. Browser code fetches the catalog from `/static/json/albums.json`. |
| `GET /music/play/?path=…` | Player shell. The browser reads the album path from the query string. |
| `GET /music/album/?path=…` | Reads one directory and its tags and durations, and may create a cached cover. |
| `GET /music/album_list` | Retired write route. Returns 410 and directs operators to `rebuild-search`. |
| `GET /music/favicon.ico` | Inherited Flask handler. Templates link to the static icon instead. |
| `/static/<path>` | Flask static rule. Includes generated catalog and artwork alongside assets. |
| `/media/…`, `/favicon.ico` | Aliases in the inherited Apache configuration. Flask alone has no media route. |

The frontend uses plain browser JavaScript, jQuery and DataTables for search, Howler for local audio, and Bulma-based CSS. `add-navbar.js` inserts shared navigation in pages and inherited Apache directory listings. `custom-navbar.js` toggles its mobile menu. The runtime consumes checked-in assets. The SCSS imports Bulma from `node_modules`. The checkout has no npm manifest, lockfile or CSS generation command.

## Legacy Mode architecture proposal

Legacy Mode is a permanent product surface derived from the immutable `pre-ai` tag. Establish it on the secured stack before substantial work on the evolving FradgifAI interface. Preserve the original layout, styling, navigation and interaction patterns where practical, including browsing and searching the music library, viewing album details and playing music in the browser. Keep a record of deviations needed for security, privacy, reliability or compatibility. Any non-essential change to the legacy user experience requires explicit product-owner approval.

| Concern | Proposed design |
| --- | --- |
| Frontend isolation | Put baseline-derived Jinja templates, styles, scripts and mode-specific assets in dedicated legacy namespaces. Scope evolving styles and scripts to their own interface. Share backend contracts and necessary security fixes. Track asset provenance and protect the legacy namespaces from incidental changes to shared frontend code. |
| Mode selection | Put a visible, keyboard-operable switch with the current mode indicated in both interfaces. Preserve the current page or album when an equivalent view exists. Use a predictable fallback otherwise. Store only the selected mode in browser-local storage. Both interfaces remain reachable when storage is unavailable. |
| Shared services | Serve both interfaces from the current Flask application using the same protected catalog, album details, artwork and media. The ops-owned anonymous gateway enforces the same policy for both modes and direct URLs. Mode selection conveys no access authority. Keep legacy autoindex behavior subject to the current access policy. |
| Maintenance | Record baseline visual and behavioral references using synthetic data. Test mode switching and local persistence, keyboard access, legacy browse-to-play behavior and authorisation parity. Review any necessary visual differences and document optional functionality that cannot operate under current policies, including Cast where applicable. |

The baseline tag remains unchanged. Legacy Mode is maintained in the current application and release artifact, with current fixes and dependencies. Serving a separate historical application from the tag would fall outside the proposed architecture.

## Configuration and hosting

| Setting | Source and effect |
| --- | --- |
| Application root | `Path(__file__).resolve().parent.parent` in [paths.py](../flask_app/paths.py). All main music/state paths derive from the checkout. |
| Media | `media/` holds the inherited libraries. Player and indexer use `media/music/complete/`. HTTP URLs assume a same-origin root mount. |
| Catalog and artwork | Flask writes `static/json/albums.json` and generated files under `static/album-art/`. The fallback JPEG is tracked. No app configuration separates writable state from static assets. |
| Python | `pyproject.toml` declares the Python requirement and runtime dependencies. `uv.lock` pins their resolution. The legacy WSGI wrappers refer to a Python 3.10 site-packages path. |
| Local entry point | `flask_app.main:app`. Direct module execution enables debug mode. See [development](development.md) for the local CLI command. |
| Apache | Two near-identical HTTP vhosts and two mod_wsgi wrappers assume legacy layout, virtualenv, Linux locale and forwarding proxy. They set headers and enable media directory indexing. WSGI files in the repository are under `apache/` while the vhosts reference installed copies in the application folder. The wrappers import the Flask object directly despite setting a legacy `FLASK_APP` value. |
| Scheduling | The historical helper calls an obsolete rebuild URL. The hourly `rebuild-search` schedule is owned by ops. |

Application code contains no login/session, identity store or authorisation policy. The legacy vhosts contain no authentication rules for the application or the media alias, and the observed files cannot establish any upstream access policy. The [proposed access policy](access-policy.md) preserves accountless listening and puts hosted access enforcement under ops control.

## External integrations

| Integration | Data and behavior | Isolated substitute |
| --- | --- | --- |
| Google Cast | Player loads the Google-hosted sender script asynchronously and configures the default media receiver with origin-scoped auto-join. The receiver needs to reach the URLs supplied by the sender. | Stub sender APIs and simulate session and queue updates. Validate real devices separately in a dedicated, owner-approved test environment. |
| Apache media URLs | Same-origin media URLs consumed by the browser. | Supply a local media alias. |

The intended nightly and stable destinations are `dev.fradgifai.com` and `fradgifai.com`. The checked-in legacy vhosts describe the predecessor only. Future orchestration and deployment belong to the private ops repository and its trusted build consumer.
