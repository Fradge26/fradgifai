# Library, data and playback

## Storage and queries

There is no database, ORM, SQL, migration system, account store or persistent playlist in the audited tree. Reads are filesystem walks, directory listings, file metadata and tag parsing. State changes are catalog and artwork writes. Development resets currently require disposable filesystem state only.

| Data | Shape and lifecycle |
| --- | --- |
| Source media | Files grouped into folders below `media/`. Music indexing and playback use `media/music/complete/`. Music tracks are selected by case-insensitive `.mp3` suffix. |
| Search catalog | `static/json/albums.json` holds `{"albums":[{"artist": "...", "album": "...", "year": 2024, "path": "..."}]}`. Year can also be a tag string or an empty string. Path is relative to the music root, currently written with native OS separators. Search downloads all rows and filters and sorts client-side. |
| Album details | `musicFiles` is a lexically sorted array of filenames, `trackDurations` maps filenames to seconds to three decimal places, `albumArt` is a URL, and `albumInfo` carries `artist` and `album`. Details are computed on every request. |
| Artwork | Generated filename is the first 12 hex characters of SHA-256 of the absolute album directory with a JPEG suffix. A pre-existing cached file wins. The first folder JPEG is resized to 400×400. An embedded ID3 APIC image is converted to JPEG at source dimensions. If no image is detected, use the tracked fallback where tag parsing permits it. |
| Access logs | External, read at request time by the inherited location page. Current log, first plaintext rotation, then numbered gzip rotations are checked for a matching request. |

## Index and metadata flow

1. `GET /music/album_list` walks the complete music tree. It examines child directories for a first regular lowercase MP3 and generally emits one row per directory containing a matching file. The music root itself is skipped as an album. Track selection depends on directory enumeration order. The scanner prefers album artist ID3 `TPE2` then track artist `TPE1`, reads `TALB` and `TDRC`, and has generic tag fallbacks and placeholders.
2. The route builds the full payload in memory and rewrites the public catalog directly. The response reports the count and time, and currently serialises a two-element array because `200` is passed to `jsonify`. There is no automatic initial catalog, incremental update, locking or atomic replacement.
3. `/music/search` loads the static JSON and DataTables builds the table. Selecting a row opens `/music/play/?path=…`. The homepage builds a separate list from folder modification times and links music entries to the same player. Homepage music scanning starts at `media/music/`, skips directories matched by a downloading-path substring and uses a broader suffix check. Those rules can produce entries the complete-music player cannot resolve.
4. `/music/album/` resolves the requested directory with `realpath` and `commonpath`, lists tracks and parses each duration with Mutagen. It parses the first enumerated MP3 again for album metadata and artwork. The containment check applies to the requested directory. Individual tracks and artwork have no equivalent containment check. Broad exceptions return raw exception strings and HTTP 500.

## Playback flow

The Music Directory autoindex sends child-directory links through
`/music/open/?path=…`, with `path` relative to `media/music/complete/`.
The route checks direct tracks with the same discovery logic as album details.
It redirects to the existing player when tracks are available and to the
original Apache listing otherwise. Use **Browse directory** in the player to
reach the listing and its individual files. Parent and file links in the
autoindex still navigate directly, with PDF files opening in the PDF viewer.

The homepage, directory listings and both players insert the shared navbar as
the first element in the body. The body uses normal document flow, and
`play.css` centers the player panel horizontally with auto margins. The
navbar scrolls with the page.

The player constructs same-origin URLs below `/media/music/complete/` using the path query parameter and encoded filenames from the album-details response. Howler uses HTML5 audio. The browser holds the current track, play/pause, progress and volume state in memory. Local next/previous wrap around the track list and local completion advances it. Downloads use the same direct media URL. Apache historically supplied the bytes and listings, so media MIME types, HTTP Range responses and URL encoding are deployment contracts to test.

The Cast sender builds a queue of the same track URLs, with the chosen start index and the default receiver. Cast has its own media/session state, listener and polling paths. The sender supports pause/resume, queue navigation and seek, while the slider controls local Howler volume. End-of-track behavior, handoff on load failure and session disconnect require browser verification. A sender API stub can exercise control logic. Receiver codec support, secure context, receiver reachability and real-device behavior require separate validation.

## Video player

Open `/video/player?file=/media/movies/Example.mkv` with a single URL-encoded
`file` parameter. Flask checks for a regular video file under `/media/movies/`
or `/media/tv/` in the configured media root and rejects symlinks below that
root. Invalid paths return HTTP 400. Missing or inaccessible files return HTTP
404. The media server supplies the same-origin video bytes at the existing
`/media/` URL and must support byte ranges for seeking.

The player menu defaults to [Movi Player](https://moviplayer.com/docs/guide/custom-element)
version 0.4.1, loaded from jsDelivr. Choose **Native browser player** to use
the browser's supported codecs and containers. Switching stops the previous
player, and the browser saves the selection locally when storage is available.
The page uses native playback if JavaScript is disabled, the Movi module fails
to load, or Movi emits a playback error.

The navbar and video header take their natural height. The active player fits
the remaining viewport using the video's dimensions once available and refits
when the viewport changes. Fullscreen is handled by the selected player.

The offline CI suite (`tests/test_video.py`) generates H.264/AAC MP4 and MKV
clips and checks the player page, encoded media URLs, partial HTTP responses and
FFmpeg decoding after a seek. For browser verification, serve representative
MP4 and MKV clips from a scratch media root over HTTPS or loopback with range
support. Open each through the player route and check picture, audio, seeking,
volume and fullscreen. For both players, use a 4:3 clip and a portrait clip
to check that the picture stays whole and reaches either the width or height
limit after metadata loads. Resize a desktop window across those limits,
rotate a mobile viewport, and check the fit again after exiting fullscreen.
Check that the navbar and header remain visible in an ordinary desktop
viewport without scrolling. Switch players
while a clip is playing and check that playback stops and only the selected
player is shown. Reload to verify the saved choice. With Movi selected, block
jsDelivr and reload the MP4 page to check native playback and the direct link.

## Compatibility points

- Keep the distinction between URL segments and filesystem paths. In the Windows smoke check the catalog and artwork URLs contained backslashes. End-to-end browser behavior remains unmeasured.
- Existing album paths act as links and data identifiers. Renames and moves change those links and the artwork key. Artwork edits do not refresh an existing cache entry.
- Catalog changes require coordination with the browser. If a future ticket replaces the JSON store or introduces a database, define migration, compatibility, rebuild and rollback from the current filesystem and generated catalog.

## PDF viewer

Open `/pdf/viewer?file=/media/sheets/Example.pdf` with a single URL-encoded
`file` parameter. The shared Apache autoindex header rewrites direct child PDF
file links to this route, including mixed-case extensions. The viewer accepts
regular PDF files below the configured media root and rejects symlinks below
that root. Malformed paths return HTTP 400. Missing or inaccessible files return
HTTP 404.

The browser's native PDF viewer loads the original same-origin `/media/` URL
in a frame that fills the available viewport below the shared navbar. The
filename appears in the browser tab title. Inline rendering depends on the
browser's PDF support.
The viewer and media URLs should use the existing media access policy. Flask
renders the page and the media server continues to serve the file bytes.

The Apache virtual host references set `X-Frame-Options: SAMEORIGIN` for PDF
file responses under `/media/` and retain `DENY` elsewhere. Carry the framing
directives into the managed Apache virtual hosts in `fradgifai-ops` so reprovisioning
preserves them. Serve the files inline as `application/pdf`, keep the existing
access rules on both routes, and keep the viewer's Content Security Policy
permitting same-origin frames.

Configure Nginx Proxy Manager to pass Apache's `X-Frame-Options` through.
Remove any rule at the proxy that hides or adds that header, and check that
any proxy Content Security Policy allows the viewer's same-origin frame.
After provisioning, verify through the public proxy that a nested PDF returns
exactly one `X-Frame-Options: SAMEORIGIN` header on a normal GET and a
single-range GET. Check that a missing PDF, a non-PDF media file, and the
viewer page each return `X-Frame-Options: DENY`. Open a nested PDF from the
autoindex in a desktop browser and confirm the document renders inside the
viewer. Check the frame layout on a mobile viewport with the navbar collapsed
and expanded.
