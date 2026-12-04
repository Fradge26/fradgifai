# Application architecture and configuration

This describes the application at the audited `develop` commit. See [baseline and findings](baseline.md) for verification and [library and playback](library-and-playback.md) for data contracts.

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

[main.py](../flask_app/main.py) constructs one Flask app at import time and registers two blueprints. The home package imports both route modules for registration. The music blueprint is mounted at `/music`. Jinja renders HTML. Flask's default static endpoint serves the checkout's `static/` directory. The browser player fetches metadata separately from audio files.

| Request | Owner and behavior |
| --- | --- |
| `GET /` | `home_route.py` scans Movies, TV, Music and Sheets, sorts matching folders by modification time and shows up to ten per library. |
| `GET /report` | Jinja placeholder linked from site navigation. |
| `GET /whereisluke` | `find_luke.py` reads inherited access logs, may query IPinfo and renders a location or fallback page. |
| `GET /music/search` | Jinja table shell. Browser code fetches the catalog from `/static/json/albums.json`. |
| `GET /music/play/?path=…` | Player shell. The browser reads the album path from the query string. |
| `GET /music/album/?path=…` | Reads one directory and its tags and durations, and may create a cached cover. |
| `GET /music/album_list` | Rebuilds the complete catalog on the calling request. |
| `GET /music/favicon.ico` | Inherited Flask handler. Templates link to the static icon instead. |
| `/static/<path>` | Flask static rule. Includes generated catalog and artwork alongside assets. |
| `/media/…`, `/favicon.ico` | Aliases in the inherited Apache configuration. Flask alone has no media route. |

The frontend uses plain browser JavaScript, jQuery and DataTables for search, Howler for local audio, Leaflet for the legacy map, and Bulma-based CSS. `add-navbar.js` inserts shared navigation in pages and inherited Apache directory listings. `custom-navbar.js` toggles its mobile menu. The runtime consumes checked-in assets. The SCSS imports Bulma from `node_modules`. The checkout has no npm manifest, lockfile or CSS generation command.

## Legacy Mode architecture proposal

Legacy Mode is a permanent product surface derived from the immutable `pre-ai` tag. Establish it on the secured stack before substantial work on the evolving FradgifAI interface. Preserve the original layout, styling, navigation and interaction patterns where practical, including browsing and searching the music library, viewing album details and playing music in the browser. Keep a record of deviations needed for security, privacy, reliability or compatibility. Any non-essential change to the legacy user experience requires explicit product-owner approval.

| Concern | Proposed design |
| --- | --- |
| Frontend isolation | Put baseline-derived Jinja templates, styles, scripts and mode-specific assets in dedicated legacy namespaces. Scope evolving styles and scripts to their own interface. Share backend contracts and necessary security fixes. Track asset provenance and protect the legacy namespaces from incidental changes to shared frontend code. |
| Mode selection | Put a visible, keyboard-operable switch with the current mode indicated in both interfaces. Preserve the current page or album when an equivalent view exists. Use a predictable fallback otherwise. Store only the selected mode in browser-local storage. Both interfaces remain reachable when storage is unavailable. |
| Shared services | Serve both interfaces from the current Flask application using the same protected catalog, album details, artwork and media. The ops-owned anonymous gateway enforces the same policy for both modes and direct URLs. Mode selection conveys no access authority. Keep the inherited location lookup disabled and legacy autoindex behavior subject to the current access policy. |
| Maintenance | Record baseline visual and behavioral references using synthetic data. Test mode switching and local persistence, keyboard access, legacy browse-to-play behavior and authorisation parity. Review any necessary visual differences and document optional functionality that cannot operate under current policies, including Cast where applicable. |

The baseline tag remains unchanged. Legacy Mode is maintained in the current application and release artifact, with current fixes and dependencies. Serving a separate historical application from the tag would fall outside the proposed architecture.

## Configuration and hosting

| Setting | Source and effect |
| --- | --- |
| Application root | `Path(__file__).resolve().parent.parent` in [paths.py](../flask_app/paths.py). All main music/state paths derive from the checkout. |
| Media | `media/` holds the inherited libraries. Player and indexer use `media/music/complete/`. HTTP URLs assume a same-origin root mount. |
| Catalog and artwork | Flask writes `static/json/albums.json` and generated files under `static/album-art/`. The fallback JPEG is tracked. No app configuration separates writable state from static assets. |
| Access logs | Fixed `/var/log/apache2` path. The route falls back when logs are missing or lookup fails. |
| Python | `requirements.txt` declares four unpinned packages. There is no declared project Python version. The legacy WSGI wrappers refer to a Python 3.10 site-packages path. |
| Local entry point | `flask_app.main:app`. Direct module execution enables debug mode. See [development](development.md) for the local CLI command. |
| Apache | Two near-identical HTTP vhosts and two mod_wsgi wrappers assume legacy layout, virtualenv, Linux locale and forwarding proxy. They set headers and enable media directory indexing. WSGI files in the repository are under `apache/` while the vhosts reference installed copies in the application folder. The wrappers import the Flask object directly despite setting a legacy `FLASK_APP` value. |
| Scheduling | The historical shell helper calls an old host and `/api/album_list`. The current route is `/music/album_list`. There is no active schedule in this repository. |

Application code contains no login/session, identity store or authorisation policy. The legacy vhosts contain no authentication rules for the application or the media alias, and the observed files cannot establish any upstream access policy. The [proposed access policy](access-policy.md) preserves accountless listening and puts hosted access enforcement under ops control.

## External integrations

| Integration | Data and behavior | Isolated substitute |
| --- | --- | --- |
| IPinfo | Backend sends an IP from an Apache log to `ipinfo.io` with a two-second timeout. It expects coordinates, city and country. Lookup failures render the fallback page. | Mock the HTTP response and use fabricated current/rotated logs if the feature is retained. |
| OpenStreetMap tiles | Leaflet requests tiles in the browser for the calculated location. | Intercept tile requests and return a local image. |
| Google Cast | Player loads the Google-hosted sender script asynchronously and configures the default media receiver with origin-scoped auto-join. The receiver needs to reach the URLs supplied by the sender. | Stub sender APIs and simulate session and queue updates. Validate real devices separately in a dedicated, owner-approved test environment. |
| Apache access logs and media URLs | Local operational inputs consumed by Flask or the browser. | Supply synthetic logs and a local media alias. |

The intended nightly and stable destinations are `dev.fradgifai.com` and `fradgifai.com`. The checked-in legacy vhosts describe the predecessor only. Future orchestration and deployment belong to the private ops repository and its trusted build consumer.
