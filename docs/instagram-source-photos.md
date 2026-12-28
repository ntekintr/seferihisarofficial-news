# Optional source photos from Instagram

The existing caption reader and public manifest remain unchanged. A separate,
optional step uses the same existing read credential and Business Discovery GET
endpoint, adding `media_type` and `media_url`. It does not request new permission,
generate a token, scrape login pages, read pagination, or publish anything. If
those fields are unavailable, caption research continues with information cards.

At most six recent, verified, unheld, publication-eligible caption items per run are selected (including the existing 48-hour news-age limit), using the same
photo subject as web articles (a story outside the reviewed topics still has its own photo). Accounts whose caption
read failed receive no extra query. Each selected account is read at most once
in this optional step. The returned caption, permalink and timestamp must still
produce the exact item from the caption manifest. A single `IMAGE`, an album's
photographs and a video's own cover are eligible (see below); archival or
illustrative labels and warnings stay cards. A video itself is never downloaded.

The API-returned CDN address is used once in memory, never persisted or logged.
Only approved Instagram/Facebook CDN host patterns over public HTTPS/DNS are
allowed. The image session carries no Graph authorization or cookies; redirects
and retries are disabled. MIME, 2 MB input, 4 megapixel, landscape and 640x300
minimum bounds apply. Metadata is stripped, pixels are reduced to at most 768px,
and the strict metadata-free JPEG validator runs before artifact export.

The one-day artifact adds `photos.json` and the cleaned JPEGs beside
`public.json`. The index contains the public source permalink, Graph media ID,
source title/time, check time, subject and SHA-256. It contains no signed CDN URL
or API response. Research has no Meta credential. It independently verifies the
caption-run timestamp, configured source, item equality, one-hour freshness,
fixed hash-derived filename, metadata schema, byte hash and strict JPEG shape.
An invalid or missing photo artifact does not invalidate captions.

Research then runs the existing pinned local CLIP subject check over all three
actual hero layouts. CLIP only rejects subject mismatches; it does not establish
people's identity, photo authenticity or exact event location. The source link
is supplied by the same Graph media row, not inferred by CLIP. Reused pixels or
media IDs cannot represent another item. Approved photos enter the same bounded
`source_photos` cache and immutable source/revision binding as web source photos.
Publication rechecks that binding, age, deployed manifest and JPEG hashes before
any claim or Meta mutation. It never fetches source media. Frozen records and
legacy photo keys keep their exact previous validation and hash behavior.

Photos retain their full frame; the existing logo, stripes and caption-only
credit rules apply. Unsupported, unavailable or rejected images use information
cards. Production `source_photos.instagram` diagnostics distinguish artifact
availability and optional API/download outcomes from approved photo assignments.
An `available` artifact is not a model approval or a social delivery. A successful
workflow is not proof of a new photo publication. Daily publication limits and
the separate weather story remain unchanged.

## Albums (28 December 2026)

Oluşum Haber's anchovy festival story was an album of clean photographs, yet its
card waited all day without one. Every permitted account's album is read
with the documented `children` field: at most its
first four `IMAGE` slides, in the published order. The cover is usually the
paper's own lettered design (logo, headline band); the photograph check refuses
it and the next slide is tried. The first clean slide is used and credited.
An account that refuses `children` is read once without it.

## The paper's own template (28 December 2026)

Oluşum Haber prints most single pictures in one fixed template: a red logo tag at
the top edge, a red section label and a black headline band at the bottom. The
owner allowed a straight crop with credit on 28 December 2026, recorded in
`photo_template_permission`. For a source with `photo_template`,
`publisher_template.py` finds the tag and the label from their flat colours and
keeps only the full-width rows between them (about 58% of the height, 1.3:1).

- Nothing is erased, covered or redrawn. A part of the thin decorative rings in
  the upper right corner stays visible.
- A picture without the logo tag (a "SON DAKİKA" text card, a clean photograph) is
  not touched; the photograph check decides as before.
- A picture with the tag that cannot be cropped cleanly is refused. The
  photograph check alone let a real template with little lettering through.
- The cropped photograph passes the same text and photograph check as any other.
- Heads near the top edge can be cut. An album's untouched slides are therefore
  tried before its cropped cover.

## Every story's own picture (28 December 2026)

Owner: "Biz o içeriğe ait görselleri mutlaka almalıyız". Of 75 items found in one
week 7 were published; most cleared cards waited for a picture their source had.

- **Videos.** A reel or video post is read through its public `thumbnail_url`
  cover. Covers and album slides must pass the photograph check, which reads them
  for printed text, whatever the account.
- **Feeds.** When an article page cannot be read or bound, `feed_pictures` takes
  the picture the paper's own RSS entry declares for that exact address, only from
  the source's reviewed photo host (`IMAGE_ORIGINS`). A removed page (404/410), an
  archival label or a lettered picture still gives none. No refusal is bypassed:
  the feed and the photo host are open to the reader under their robots rules.
- **One unreadable page.** A `detail_*` error no longer blocks the source's other
  news. Its events still wait, because their page is where a cancellation appears.
- **Size.** The longest side must be 600 pixels (640 before): Seferihisar Gündem
  publishes 607x360 photographs.
- **Held stories** (an editorial or district hold) use none of the photo reads.
- **What counts as a photograph.** For the publisher's own picture of an exact
  article the model check asks only "photograph or graphic?" (`ARTICLE_LABELS`).
  It refused 26 of 72 real pictures before, among them Teos and the town hall; 5
  now. All 17 posters, catalogues and lettered cards measured stay refused; an
  uncropped Oluşum Haber template passes it, so that template is cropped or refused
  earlier. Topic checks (`festival`, `traffic`, ...) are unchanged.

Primary API field reference: Meta's official generated
[IGMedia SDK](https://github.com/facebook/facebook-python-business-sdk/blob/main/facebook_business/adobjects/igmedia.py).
Field existence does not establish Business Discovery permission for a given
account; the normal cloud run determines availability using the current credential.
