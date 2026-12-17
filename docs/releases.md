# Preparing Release Notes

The shared menu links to `/releases`. Flask reads the UTF-8 Markdown files in
`flask_app/releases/` from the application bundle. It needs no network access
to build the page. Each file travels with its release, including on rollback.
Keep previous files and their names so links such as
`/releases#release-2026.12.1` continue to work.

For a production candidate, compare the previous production revision with
the candidate. Review merged pull requests, completed issues and the original
public requests. Summarise practical changes, fixes and remaining limitations.
AI can help draft the copy. Routine development merges produce no entries.

Use one `YYYY.MM.N.md` file per production release. Start N at 1 each month
and increment it even for two releases on the same day. The publication date
must fall in that month. The supported Markdown subset looks like this for
`2027.01.1.md`.

```md
# A short title
2027-01-03

## Improvements

- A single line of plain text per item.

## User requests

- A change suggested by a listener. [Original request](/requests/?focus=42)
```

Use only **New features**, **Improvements**, **Bug fixes**, **User requests**,
**Known issues** and **Under the bonnet** as section headings. Omit unused
sections. The optional trailing link uses a published feature request's
numeric ID. Other inline markup and HTML are displayed as text. Invalid
files are skipped on the page and checked by the backend suite.

The inaugural comparison starts at the `pre-ai` commit recorded in
[the baseline](baseline.md). Its provisional entry uses `Draft YYYY-MM-DD`
to show the preparation date on development builds. Drafts are visible.
Before promotion the owner reviews and amends the text, confirms the version
and filename, and replaces the draft line with the actual publication date.
Only the owner approves promotion to `master` with the corresponding notes.
