# FradgifAI — product discovery and backlog refinement

**Date:** 7 December 2026  
**Status:** Owner interview findings; input to later Codex planning, not implementation authorisation.

## 1. Product direction

FradgifAI is an open, free, anonymous and somewhat anarchic personal media library shared with friends. It should become an enthusiast's music workstation and communal discovery space, not a commercial streaming service or social network.

The owner's main use cases are continuous background listening for several hours, sharing music with friends, and exploring relationships between artists, releases, labels and styles (currently limited). Build on the existing curated collection rather than trying to replicate Spotify.

**Actual user behaviour:** Most other users primarily visit the site to watch videos, not listen to music. Native file playback performance is a common user complaint. Video playback reliability and performance are therefore high-priority user needs, even though the owner's own interests lean towards music.

Prefer useful, incremental features and maintained open-source components. Accept reversible experiments on develop. Preserve the existing production release boundary and read-only media mounts.

## 2. Playback — high priority

- Persistent playback while navigating between site pages.
- Gapless playback for continuous mixes and mixed albums.
- Editable playback queue with drag-and-drop reordering.
- Context menus for tracks and releases: Play next and Add to queue; Play now is a natural companion action.
- Provide equivalent accessible/touch actions rather than relying exclusively on right-click.
- Preserve release order when queueing an entire album or compilation.
- Consider retaining queue and playback position across refreshes (proposed, not explicitly prioritised).

Mixes do not require a dedicated special-purpose player if ordinary playback works well. Crossfade, waveform displays, equalisation, visualisers and other advanced playback features were discussed but not selected as priorities.

## 3. Library discovery and navigation — high priority

Provide multiple complementary views of the same collection:

- Original directory browsing, retaining existing styling and navigation in the short term.
- Artwork grid.
- Dense, sortable and filterable release/track tables, particularly where metadata quality supports them.
- Discovery views based on connected metadata.

Metadata should be actionable links, not just text. Artist names lead to artist pages, labels to label pages, years to relevant releases, and genres/styles/tags to matching selections. Artist views should include compilation appearances where available. Album artwork and release names should lead to release details.

Allow users to turn a filtered library selection into a queue or smart playlist. Do not show misleading precision where metadata is missing or unreliable.

### Smart playlists

A central feature supporting both long listening sessions and discovery. Configurable rules could include:

- Artist, label, genre/style, year or year range, community tags, recently added and listening history where available.
- Include/exclude criteria.
- Playback by individual tracks or complete releases (including DJ mixes as ordinary tracks/releases).
- Random, chronological, recently added or least-played ordering.
- Finite playlists or continuously replenished queues.
- Save, edit and share playlist rules.

Example sessions: random 1993–1998 jungle releases; chronological exploration of a record label; ambient background listening; forgotten albums; music positively rated by friends. The precise rule model and persistence mechanism are for technical planning.

### Natural-language smart playlists — ambitious product goal

Aim for natural language to become a first-class way of defining smart playlists, not merely a search interface. Users should ultimately be able to describe a listening session in ordinary language, save and refine its rules, and continuously play matching media. Support natural-language exploration of the actual collection, e.g. “Give me two hours of atmospheric mid-90s jungle.” AI may translate requests into library filters or smart playlist rules. Results must refer to owned/available media, not hallucinated releases. Determine model/provider, costs and interface later; conventional browsing and playlists must remain useful without AI.

## 4. Metadata and curation

Existing folder names and embedded tags are the immediate foundation. Better-curated metadata is important for the dense views and connected discovery.

**Owner requirements:**
- Extract and organise available basic metadata.
- Bulk editing of release metadata.
- Automatic release identification.
- Free-form custom user tags.
- Simple thumbs up/down feedback.

**Suggested implementation outcomes:**
- Normalise inconsistent artist/label identities and handle missing/conflicting tags.
- Allow administrative review of uncertain automated matches and bulk corrections.
- Keep curated metadata, community tags and ratings distinct from original source metadata.
- Store changes separately from the media files; never write to the shared source collection.

Discogs matching/enrichment is desirable if practical, but not high priority. Audio analysis (BPM, key, sonic similarity) is low priority. Automatic identification is wanted even if a complete Discogs integration is deferred. The existing metadata quality and architecture should determine the sequence. Media metadata attribution and identification need not take place on the website or deployment host: offline or off-site batch processing and importing curated metadata are acceptable. Evaluate this option rather than assuming that the web application must perform all enrichment itself.

## 5. Community and identity

Open, free, anonymous and anarchic is a core product preference. Friends are unlikely to want another login or trust a home-grown password system. The owner has not settled on an identity mechanism and recognises anonymous interaction can cause abuse and persistence problems.

Keep participation frictionless: thumbs up/down and custom tagging are the principal casual contributions; don't expect users to curate formal metadata or engage extensively.

Possible approaches to evaluate, not agreed technical requirements:
- Anonymous browsing and listening.
- Browser-local preferences or pseudonymous identity.
- Shareable playlists without registration.
- Optional passwordless identity only if justified by cross-device continuity or other real needs.
- Basic rate limits and moderation for shared interactions; avoid elaborate account infrastructure.

Do not introduce mandatory user registration as a default. Decide how votes, tags, attribution, duplicate submissions and removal/moderation work before implementing shared state. Avoid unnecessary collection of personal data.

### Requests

Two explicit user-facing features:
- Media request page: request missing music or other media.
- Site feature request page: submit ideas for FradgifAI improvements.

Suggested workflow: show requests and their status; optionally allow lightweight voting. Site requests can feed the development backlog, but the owner controls admission via agent-ready. Do not give public users direct authority to trigger autonomous development or expose controller credentials. The exact integration and triage policy remain open.

## 6. Radio

The owner wants a music radio channel, potentially Icecast.

Candidate features:
- A continuous station running independently of browser sessions.
- Smart playlist-driven programming.
- Optional communal queue contributions or guest DJ control.
- Potential themed stations later.

Evaluate Icecast and Liquidsoap as maintained components rather than writing a streaming server. Begin with a single useful station. Live listener synchronisation, station administration and external radio integration are not yet specified. Radio is distinct from a personal continuously replenished queue.

## 7. Other media

- Video (high priority): investigate and improve native file playback performance and reliability, including startup delays, buffering, seeking and format compatibility. Establish a practical baseline using representative media and real user conditions rather than assuming a player replacement alone fixes the problem.
- Video player: provide Up Next and Play Next for TV series, with episode-aware ordering and an easy way to continue to the next episode. Whether automatic continuation is enabled by default remains open.
- Video component selection: consider Movi Player as a candidate, not a mandated dependency. Assess real collection formats (MP4/H.264, H.265, MKV), browser compatibility and practical fallback approaches before choosing.
- Sheet music: integrated PDF viewer.
- Preserve existing directory navigation across the media libraries.
- No special DJ mix interface required if ordinary playback meets the above requirements.

## 8. Visual identity — agreed direction

**Underground independent record shop meets classic desktop media workstation.**

A defined, version-controlled visual language is required so autonomous agents build coherent features. It may evolve through explicit design tickets; it is not immutable. Consider a docs/design.md specification and shared CSS tokens/components.

Functional references: foobar2000, Discogs, Soulseek. Aesthetic references: independent record shops, Bandcamp, traditional hi-fi equipment, and early independent music websites. Use these as inspiration, not exact copies.

### Positive design principles
- Dark, understated, slightly industrial aesthetic; artwork provides colour and character.
- Compact, information-rich layouts with tables and lists where appropriate.
- Consistent navigation and persistent player across media sections.
- Shared typography, colour, spacing, icons, interaction states and controls.
- Minimal rounding, subtle borders, flat surfaces and functional labels.
- Monospace is a useful option for technical metadata, catalogue numbers and durations.
- Desktop information density without making mobile/touch use impractical.
- Accessible contrast, focus indicators and keyboard interaction.
- Multiple views: directory, artwork and detailed table, rather than forcing every task into a single layout.

### Explicit anti-AI-slop rules

Avoid generic AI-generated SaaS website clichés:
- Purple/blue gradients, glassmorphism, gratuitous shadows and floating panels.
- Nested rounded cards, huge radii, pill-shaped everything and excessive whitespace.
- Giant headings, marketing hero banners, filler copy and ornamental badges.
- Gratuitous animations, decorative AI illustrations and emoji-as-interface-icons.
- Identical card grids for every feature, meaningless dashboard statistics and engagement-oriented design.
- Unrelated visual rewrites and gratuitous framework changes in ordinary feature tickets.

Prefer real album artwork, rectangular controls, tables, lists, restrained typography, meaningful statuses, purposeful interaction and a distinctive enthusiast-oriented identity.

Ordinary feature tickets must follow the prevailing design specification. Explicitly authorised design tickets may change the specification and shared components. Frontend review should check visual consistency and usability pragmatically, without blocking progress for subjective minor nitpicks.

## 9. Provisional planning sequence

This is a suggested dependency order, not an approved numbered roadmap or ticket list.

| Stage | Focus |
|---|---|
| Foundations | Reconcile existing backlog; preserve legacy features (including autoindex issue #26); define theme/design conventions and improve basic metadata model where necessary. |
| Video playback | Investigate common native playback performance problems early; improve reliable playback and add TV episode continuation. |
| Core listening | Persistent player, queue editing/context actions, gapless playback. |
| Library discovery | Linked metadata pages, dense table and artwork views, filtering and smart playlists. |
| Feedback and requests | User media/site request pages, simple ratings and custom tags, shareable playlists. |
| Enrichment | Bulk curation, automatic identification and AI discovery; sequence based on data dependencies. |
| Parallel/incremental enhancements | Radio and PDF viewer when dependencies permit; video improvements should start early. |
| Lower priority | Discogs enrichment, audio analysis and more elaborate social functionality. |

The request pages are high-value early features and need not wait for playback or metadata overhauls. Video playback is especially important to existing users. Natural-language smart playlists are an ambitious explicit goal; radio and AI discovery are explicit interests, not speculative throwaway ideas. Final sequencing should account for existing work and technical feasibility rather than treating this table as a rigid schedule.

## 10. Repository and operational boundaries

- Fradge26/fradgifai: application, resources, tests, application-specific Apache/WSGI configuration, feature backlog and design specification.
- Fradge26/fradgifai-ops: existing delivery controller, deployment mechanisms, scheduling and reporting. Occasional supervised maintenance only; no self-modifying controller or new ops issue-routing label required.
- Keep the established agent-ready admission mechanism, existing pragmatic independent review and exact-candidate CI.
- Automated integration into develop and nightly development deployments; owner-controlled master promotion.
- CT219 is the development application environment; CT203 production remains separate. Preserve read-only access to shared media and separate development state.
- For autoindex, keep site presentation in versioned application resources rather than inline Apache markup. Any necessary updater support for a declarative header reference belongs to a small supervised Ops change. Do not expand access beyond the existing development access rules.

## 11. Handoff to Codex

Use this document alongside the current repository, existing backlog, issues, AGENTS.md and architecture/design documentation.

Planning task:
1. Inspect the current application and existing backlog before proposing new tickets.
2. Map the interview outcomes to existing features/issues; avoid duplicates and note gaps.
3. Identify dependencies, feasible incremental slices and maintained component options where useful.
4. Propose a prioritised roadmap with practical acceptance criteria and appropriately sized issues.
5. Distinguish explicit owner requirements from suggested implementation choices and unresolved questions.
6. Identify any decisions genuinely needing owner input (especially identity, metadata persistence, AI provider, radio operation and video compatibility).
7. Keep planning focused on application value. Do not reopen archived containment experiments, replace the controller, or introduce speculative infrastructure.

Do not implement features, alter GitHub issues/labels, admit tickets or change live infrastructure merely because this discovery document exists. Obtain approval of the refined plan first.
