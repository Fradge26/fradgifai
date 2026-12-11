# Library, data and playback

## Storage and queries

There is no database, ORM, SQL, migration system, account store or persistent playlist in the audited tree. Reads are filesystem walks, directory listings, file metadata and tag parsing. State changes are catalog and artwork writes. Development resets currently require disposable filesystem state only.

| Data | Shape and lifecycle |
| --- | --- |
| Source media | Files grouped into folders below `media/`. Music indexing and playback use `media/music/complete/`. Music tracks are selected by case-insensitive `.mp3` suffix. |
| Search snapshot | A private JSON file holds separate album, movie, TV, and PDF lists. Paths use forward slashes. Global Search reads this snapshot and filters results on the server. |
| Music Search compatibility | `/static/json/albums.json` serves `{"albums":[{"artist": "...", "album": "...", "year": 2024, "path": "..."}]}` using the snapshot's album list. Year can also be a tag string or an empty string. Before the first rebuild, the endpoint can still serve the previous catalog file. |
| Album details | `musicFiles` is a lexically sorted array of filenames, `trackDurations` maps filenames to seconds to three decimal places, `albumArt` is a URL, and `albumInfo` carries `artist` and `album`. Details are computed on every request. |
| Artwork | Generated filename is the first 12 hex characters of SHA-256 of the absolute album directory with a JPEG suffix. A pre-existing cached file wins. The first folder JPEG is resized to 400×400. An embedded ID3 APIC image is converted to JPEG at source dimensions. If no image is detected, use the tracked fallback where tag parsing permits it. |

## Index and metadata flow

1. `rebuild-search` walks the complete music tree and indexes one album per qualifying folder. It prefers a valid lowercase `.mp3` for representative tags, reads album artist ID3 `TPE2` or track artist `TPE1`, and reads `TALB` and `TDRC`.
2. The same command indexes filenames and parent paths for Movies, TV, and PDFs in Sheet Music. It publishes these groups and Albums together so readers always see a complete snapshot.
3. `/search` links to the existing album player, video player, or PDF viewer. `/music/search` still loads the album JSON and uses DataTables. Latest Media is built separately from folder modification times when its sections are opened.
4. `/music/album/` resolves the requested directory with `realpath` and `commonpath`, lists tracks and parses each duration with Mutagen. It parses the first enumerated MP3 again for album metadata and artwork. The containment check applies to the requested directory. Individual tracks and artwork have no equivalent containment check. Broad exceptions return raw exception strings and HTTP 500.

The homepage Search section serves results at `/?q=…` and keeps filters and
pagination on the homepage. The navbar magnifying glass submits to
`/search?q=…` from any page. Both use the same snapshot and accept `q`, `type`,
and `page`. The navbar uses the locally served, Apache-licensed
[Google Material Symbols Outlined Search icon](https://fonts.gstatic.com/s/i/short-term/release/materialsymbolsoutlined/search/default/24px.svg).
The icon follows **Sheet Music** on desktop and sits beside the logo on
narrower screens.
The **Music** link opens the directory at `/media/music/complete/` from
both the navbar and Media Libraries. Use Global Search's **Albums** filter
to search music.

## Playback flow

The homepage loads each Latest Media category when it opens. The scan stops
checking filenames after the first match in each folder and keeps the ten
most recently modified qualifying folders. Each Flask worker
reuses successful results for 60 seconds after the scan completes and combines
concurrent requests for the same category into one scan. Responses use
`Cache-Control: private, no-store` so browsers and shared caches do not
store them separately from the app's cache.

The Music Directory autoindex sends child-directory links through
`/music/open/?path=…`, with `path` relative to `media/music/complete/`.
The route checks direct tracks with the same discovery logic as album details.
It redirects to the existing player when tracks are available and to the
original Apache listing otherwise. Use **Browse directory** in the player's
**More options** menu to reach the listing and its individual files. The link
uses Google's locally served Material Symbols Outlined
[`folder_open` SVG](https://fonts.gstatic.com/s/i/short-term/release/materialsymbolsoutlined/folder_open/wght700/40px.svg).
Parent and file links in the
autoindex still navigate directly, with PDF files opening in the PDF viewer.

The homepage, directory listings and both players insert the shared navbar as
the first element in the body. The body uses normal document flow, and
`play.css` centers the player panel horizontally with auto margins. The
navbar scrolls with the page. Devices that support hover show the links in one
row from 640 px wide. Touch-only layouts keep the burger below 1024 px.
The expanded burger menu overlays the content beneath the navbar. Opening
the menu closes navbar search, and opening search closes the menu.

To check the layout in a browser, toggle the burger on the homepage and a
player below 640 px and at 800 px with touch-only input. The content below
the navbar should stay in place and the open menu links should be clickable.
Toggle search and the burger in both orders to check that only the most
recently opened panel is visible. At 800 px with hover and at 1024 px,
verify that the links appear in the navbar row.

The player constructs same-origin URLs below `/media/music/complete/` using the path query parameter and encoded filenames from the album-details response. Howler uses HTML5 audio. The browser holds the current track, play/pause, progress and volume state in memory. Local next/previous wrap around the track list and local completion advances it. Downloads use the same direct media URL. Apache historically supplied the bytes and listings, so media MIME types, HTTP Range responses and URL encoding are deployment contracts to test.

In the music player, open **More options** to find **Cast to device**. The
three-dot icon is Google's Material Symbols Outlined
[`more_vert` SVG](https://fonts.gstatic.com/s/i/short-term/release/materialsymbolsoutlined/more_vert/wght700/40px.svg),
served locally in the same blue as the playback controls. If the Cast launcher
is unavailable, the menu shows a grey Google Material Symbols Outlined
[`cast_warning` SVG](https://fonts.gstatic.com/s/i/short-term/release/materialsymbolsoutlined/cast_warning/wght700/40px.svg).

The Cast sender builds a queue of the same track URLs, with the chosen start index and the default receiver. Cast has its own media/session state, listener and polling paths. The sender supports pause/resume, queue navigation and seek, while the slider controls local Howler volume. End-of-track behavior, handoff on load failure and session disconnect require browser verification. A sender API stub can exercise control logic. Receiver codec support, secure context, receiver reachability and real-device behavior require separate validation.

The **Tooltips** toggle in **More options** uses Google's circled question
mark, crossed out when tooltips are off. Tooltips start off, and the setting
stays in the browser.
Track time, volume, and ZIP messages remain available in the page status bar.
[Google Material Symbols Help SVG](https://fonts.gstatic.com/s/i/short-term/release/materialsymbolsoutlined/help/wght700/40px.svg)

**Download album ZIP** in **More options** packages the tracks loaded in the
player. The browser fetches each track sequentially from its same-origin media
URL, so the listening session needs access to every track for the whole download.
Where supported, the browser opens Save As before fetching tracks. Other
browsers use their standard download behavior. The suggested filename is
`Artist - Album.zip` using the displayed metadata, with the album folder
name as the fallback. The browser holds the archive in memory and saves it
once all tracks succeed.

The action uses Google's Material Symbols Outlined
[`folder_zip` SVG](https://fonts.gstatic.com/s/i/short-term/release/materialsymbolsoutlined/folder_zip/wght700/40px.svg)
and the MIT-licensed [fflate 0.8.2 browser module](https://registry.npmjs.org/fflate/-/fflate-0.8.2.tgz).
The vendored module is the package's `esm/browser.js` served as `browser.mjs`.
The source archive has integrity
`sha512-cPJU47OaAoCbg0pBvzsgpTPhmhqI5eJjh/JIu8tPj5q+T7iLvW/JAYUqmE7KOB4R1ZyEhzBaIQpQpardBF5z8A==`.

## Video player

Open `/video/player?file=/media/movies/Example.mkv` with a single URL-encoded
`file` parameter. Flask checks for a regular video file under `/media/movies/`
or `/media/tv/` in the configured media root and rejects symlinks below that
root. Invalid paths return HTTP 400. Missing or inaccessible files return HTTP
404. The media server supplies the same-origin video bytes at the existing
`/media/` URL and must support byte ranges for seeking.

The player menu defaults to [Movi Player](https://moviplayer.com/docs/guide/custom-element)
version 0.4.1, loaded from jsDelivr. Choose **Browser player** to use
the browser's supported codecs and containers. Switching stops the previous
player, and the browser saves the selection locally when storage is available.
The page uses native playback if JavaScript is disabled, the Movi module fails
to load, or Movi emits a playback error.

Both players offer regular sibling `.srt` files, including uppercase extensions,
in filename order. Each option uses the filename as its label. Sidecar subtitles
start off and can be changed or turned off in the player's subtitle menu. Movi
also offers embedded tracks.

`GET /video/subtitle` takes the same encoded `file` parameter and one `track`
basename. It revalidates the video and subtitle, converts UTF-8 SRT to WebVTT
on request and serves it as `text/vtt` with private, no-store caching. Invalid
parameters return HTTP 400. Missing or inaccessible tracks return HTTP 404,
and malformed tracks return HTTP 422. Video playback can continue when a
subtitle fails to load.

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
shown. Reload to verify the saved choice. The offline browser harness checks
Movi track registration with a test element, then blocks the module to check
native fallback, track selection, cue timing during playback and after seeking,
and switching subtitles off. To verify Movi 0.4.1 itself, load the pinned module
in an authorised development browser session. Test with a synthetic video with
an embedded track and two differently named SRTs. Check that the menu initially
shows Off, lists the filenames and the embedded track, and displays the right
cues during playback and after seeking. Switch tracks and then select Off.

Before hosted rollout, verify that the ops-owned anonymous gateway protects
the subtitle endpoint under the same policy as the player page. Check that a
direct subtitle request without a valid anonymous cookie is denied or
challenged, and that the same request with a valid cookie returns WebVTT.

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
navbar. **Fit page** brings the whole current page into view and adjusts the
zoom when the viewer resizes. **Download PDF** saves the original file from
the same media URL. Flask renders the viewer page and the media server serves
the PDF bytes.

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
