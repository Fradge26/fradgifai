# Fradgify

**Fradgify** is a web-based user interface designed for hosting and managing media libraries. It is built upon the following technologies:
 - Apache Web Server for reliable and efficient hosting
 - Flask as the backend framework, utilising Jinja templates for dynamic and customisable rendering
 - Howler.js combined with custom JavaScript for a simple media player
 - Bulma CSS for a modern and responsive design

See [the development bootstrap](docs/development.md#ubuntu-2604-development-bootstrap) for the pinned runtime and isolated sessions.

## About

The shared navbar links to `/about`. Edit the essay in
`flask_app/templates/about-article.html`. The layout lives in `about.html`.
The navbar's existing availability check also reveals the essay's submission
links when Requests is enabled.

## Requests

Open **Requests** from the listener navigation to browse, submit and vote.
Features live at /requests/ and content at /requests/content/. Requests are
public immediately. Leave out personal information.

| Category | Required | Optional |
| --- | --- | --- |
| Film | Title | Year, IMDb URL, notes |
| TV | Series title | Year, season, episode, IMDb URL, TheTVDB URL, notes |
| Music | Artist, title | Year, catalogue number, Discogs URL, notes |
| Sheet Music | Piece title | Instrument, composer, arranger, difficulty, key, MuseScore URL, notes |

For TV, leave both numbers blank for the entire series, supply a season for
that season, or supply both numbers for one episode.

Owners can moderate at /admin/requests/manage through the private ingress.
See the [Requests contract](docs/access-policy.md#requests-application-contract)
for access, migration and backup instructions. Keep the existing feedback
database paths and signing keys. Update ingress routing for /requests/ and
/admin/requests and retain the old listener GET paths for redirects.
