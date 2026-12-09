# Library, data and playback

## Storage and queries

There is no database, ORM, SQL, migration system, account store or persistent playlist in the audited tree. Reads are filesystem walks, directory listings, file metadata and tag parsing. State changes are catalog and artwork writes. Development resets currently require disposable filesystem state only.

| Data | Shape and lifecycle |
| --- | --- |
| Source media | Files grouped into folders below `media/`. Music indexing and playback use `media/music/complete/`. Music tracks are selected by case-insensitive `.mp3` suffix. |
| Search catalog | `static/json/albums.json` holds `{"albums":[{"artist": "...", "album": "...", "year": 2024, "path": "..."}]}`. Year can also be a tag string or an empty string. Path is relative to the music root, written with forward slashes. Search downloads all rows and filters and sorts client-side. |
| Album details | `musicFiles` is a lexically sorted array of filenames, `trackDurations` maps filenames to seconds to three decimal places, `albumArt` is a URL, and `albumInfo` carries `artist` and `album`. Details are computed on every request. |
| Artwork | Generated filename is the first 12 hex characters of SHA-256 of the absolute album directory with a JPEG suffix. A pre-existing cached file wins. The first folder JPEG is resized to 400×400. An embedded ID3 APIC image is converted to JPEG at source dimensions. If no image is detected, use the tracked fallback where tag parsing permits it. |

## Index and metadata flow

1. The owner rebuild command scans child directories below the complete music root. It selects the first regular lowercase `.mp3` in filesystem order, falling back to the first regular mixed- or uppercase variant. The music root itself is excluded. The scanner prefers album artist ID3 `TPE2` then track artist `TPE1`, reads `TALB` and `TDRC`, and retains generic tag fallbacks and placeholders.
2. The command streams rows to a private staging directory beside the destination, flushes and syncs the file, then atomically replaces the catalog on the same filesystem. Flask opens one snapshot per response and sends it with `Cache-Control: private, no-store`. A reader with the previous file open can finish reading it after replacement.
3. `/music/search` loads the static JSON and DataTables builds the table. Selecting a row opens `/music/play/?path=…`. The homepage builds a separate list from folder modification times and links music entries to the same player. Homepage music scanning starts at `media/music/`, skips directories matched by a downloading-path substring and uses a broader suffix check. Those rules can produce entries the complete-music player cannot resolve.
4. `/music/album/` resolves the requested directory with `realpath` and `commonpath`, lists tracks and parses each duration with Mutagen. It parses the first enumerated MP3 again for album metadata and artwork. The containment check applies to the requested directory. Individual tracks and artwork have no equivalent containment check. Broad exceptions return raw exception strings and HTTP 500.

## Owner catalog rebuild

Run the following from the checkout with the same media and catalog paths as
the application. Create the complete music root first, even for an empty library.

```sh
uv run --locked flask --app flask_app.main music rebuild-catalog
```

The command is a synchronous local operation. The owner or an ops-controlled
job needs shell access and write permission on the catalog directory. Give the
web service read access to the published catalog and keep the directory writable
only by trusted operators. New catalogs use mode `0640`. Replacements retain
existing read/write mode bits and take ownership from the writing process and
filesystem. A shared setgid directory can give both processes the same reader
group. The listener gateway continues to govern catalog reads. The former
`/music/album_list` HTTP URL returns 404 for every method. Scheduling remains
an owner and ops decision.

One writer per resolved destination directory can hold the nonblocking
filesystem lock. A second invocation exits with status 1 and can retry after
the first finishes. The command targets Linux and a local filesystem supporting
directory locks and atomic rename. It exits 0 after publication and reports
the published and skipped counts. Fatal errors exit nonzero and retain the
previous catalog if replacement has not occurred. A forced termination before
replacement can leave a private `.catalog-build-*` staging directory. An
operator can remove it after confirming no rebuild holds the lock. Keep staging
directories out of any direct static server aliases or listings.

The scanner bounds work to 250,000 directory entries, 512 MiB per selected
track and 64 MiB of serialized output. It checks a five-minute deadline during
the scan and before publication. This is a cooperative deadline. An ops job
can enforce a process timeout for stalled filesystem or metadata calls.
Exhausting the scan, output or elapsed-time budget fails the rebuild. Directory
enumeration or publication errors also fail the rebuild.

Symlink directories are omitted and symlink tracks are skipped. If a selected
track is unreadable, oversized, unrecognized, has malformed tags, or belongs
to an unsupported path, its album is omitted and the rest of the scan
continues. The command reports up to 100 diagnostics with reason and the first
16 hex characters of SHA-256 of the filesystem-encoded, slash-separated
root-relative track path. Match that reference locally when investigating.
Keep this output with owner operations logs. Directory and filesystem error
messages report a fixed description or an error code.

To check browser rendering and navigation, serve the checkout over loopback
with `python -m http.server --bind 127.0.0.1 8000` and open
`http://127.0.0.1:8000/tests/catalog-browser.html` from a checkout with synthetic
data only. The page uses the bundled DataTables and production search script,
injects a synthetic catalog, and reports PASS after verifying literal tag text
and the normalized player URL.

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

The navbar and video header take their natural height. The title and player
menu start at the left gutter and share a row when space permits. The menu
wraps as a unit. The playback area has matching `0.5rem` left, right and
bottom gutters. The active player fits inside that area using the video's
dimensions once available. Fullscreen is handled by the selected player.

The offline CI suite (`tests/test_video.py`) generates H.264/AAC MP4 and MKV
clips and checks the player page, encoded media URLs, partial HTTP responses and
FFmpeg decoding after a seek. For browser verification, serve representative
MP4 and MKV clips from a scratch media root over HTTPS or loopback with range
support. Open each through the player route and check picture, audio, seeking,
volume and fullscreen. For both players, use a 4:3 clip and a portrait clip
to check that the picture stays whole and reaches either the width or height
limit after metadata loads. Resize a desktop window across those limits,
rotate a mobile viewport, and check the fit again after exiting fullscreen.
For both players, check that the title and menu share a left-aligned row on
desktop and that the menu moves below the title on a narrow viewport when
needed. Use a long filename without spaces to check for horizontal scrolling.
Check the three gutters and confirm that the controls remain reachable by
scrolling in a short viewport. Disable JavaScript and reload to check the
title and native playback layout with the menu hidden. Switch players while a
clip is playing and check that playback stops and only the selected player is
shown. Reload to verify the saved choice. With Movi selected, block jsDelivr
and reload the MP4 page to check native playback and the direct link.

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

The viewer uses PDF.js in the browser. It fetches the original same-origin
`/media/` URL under the existing media access policy. The document starts at
page width, with scrolling, page navigation and zoom controls below the shared
navbar. Flask renders the viewer page and the media server serves the PDF bytes.

The application ships the PDF.js runtime and its supporting assets under
`static/vendor/pdfjs/5.4.624/`. A clean checkout serves those files directly,
including the ES modules with a JavaScript MIME type. The viewer script,
worker, supporting assets, and PDFs use the application origin.

The vendored files come from the
[pdfjs-dist 5.4.624 package](https://registry.npmjs.org/pdfjs-dist/5.4.624).
The source archive has integrity
`sha512-sm6TxKTtWv1Oh6n3C6J6a8odejb5uO4A4zo/2dgkHuC0iu8ZMAXOezEODkVaoVp8nX1Xzr+0WxFJJmUr45hQzg==`.
The vendored copy includes the distribution and supporting asset licences.

After deployment, the owner checks inline playback in desktop Chrome and
Chrome for Android using a nested, multipage PDF opened from the autoindex.
