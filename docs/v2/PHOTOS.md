# Photo books, carousels and slideshows

[Studio guide](../trip-editions.md) · [Architecture](README.md)

For one PDF, use `--request "a photo album"` or `--request "a complete photo album"`. The following instructions cover the larger album bundle and daily slideshow product.

## Photo stories

Ask the MemoryCurator skill to make an Instagram album with floating photos. It uses the same local `--only albums` plan, review and delivery stages as the two PDF books. No Instagram login, upload or music service is involved.

- Swipe through the numbered `Carousel 01.jpg` files in order. Each pair shares a panoramic scene across two 1080 × 1350 pages.
- Play `Floating photos.mp4` for automatic progression. It is a silent 1080 × 1920 H.264 video at 30 fps. Each print gets 3.5 seconds including its transition. Add music when posting if desired.
- Keep `Highlights.pdf` and `Complete.pdf` as the short and extended private editions.

For manual CLI editing, set `"social": true` in the planned `albums/book.json` to sample up to 20 photos in Highlights order. Omit the field to keep the two-book workflow. For custom sequencing, use one to five spreads like this example, replacing the names with relative paths from the complete selection.

```json
{
  "social": [
    {
      "title": "The coast",
      "caption": "Our first morning by the water",
      "photos": ["bay.jpg", "walking.jpg", "pier.jpg", "friends.jpg"]
    }
  ]
}
```

Use one to four unique photos per spread. The first fills the backdrop. Remaining photos appear as prints. All photos appear individually in the motion edition. Avoid repeating a photo between spreads. The first spread is the cover. Keep titles and captions brief. The credit uses the author field, so check it for private information. Review both sides of each seam and the movement before delivery. The checks enforce photo membership, output count, JPEG dimensions and EXIF removal, video length, frame decoding and silence. They cannot judge whether a face is obscured by a print.

### Daily floating slideshows with music

A standard V2 collection with photos automatically schedules `slideshows` alongside `albums`. Video-only collections skip both. Use `--only slideshows` at each stage for a focused run. The standalone product owns `Floating photos - Overview.mp4` and one `Floating photos - Day NN.mp4` for each approved photo chapter. The separate albums product owns books, optional carousel and silent slideshow. Older scored album plans still work in album-only runs. Avoid enabling legacy inline music when the separate product is scheduled.

The [planner](../../memory_curator_engine/studio/slideshows.py) selects distinct, long-enough tracks from the verified local catalog. It proposes a separate book, chooses up to 24 photos per day, and prepares AAC previews. A collection may reuse music from a prior trip. No paid call, publication or download is authorized by planning. See `music` in the plan response and `slideshow-request.json` in the editable workspace.

- `listening_required` means previews are ready in `slideshow-auditions`. Review the edit and listen before recording evidence. The CLI holds unreviewed mixes.
- `slideshow_music_required` means the local catalog could not supply suitable scores. The skill can prepare authorized music for this plan using the procedure below.
- `slideshow_day_limit` means more than ten photo chapters need editorial grouping or separate runs. Never silently omit a day.

1. **Executive Producer and photo director.** Inspect the source sheets and chronology. Group the complete book into one chapter per actual day, correcting camera clocks or missing markers from evidence. Pick an opening, progression, personal moments and payoff. Compare the chronological sample with a manually directed selection. Favor distinct moments and check every caption. A group of up to four photos shares one background and caption. Short days keep their real photo count.
2. **Audio director.** Choose a different authorized instrumental for each film. When generating music through Sound, send only a generic musical description and target duration. Keep raw recordings and continuation files private. Workers stay offline. Prepare a stereo 48 kHz PCM16 WAV per cut. Listen for natural endings and adjust daily pacing within 2 to 4.5 seconds per photo. The overview stays at 3.5 seconds per photo.
3. **Proposal and independent checks.** For a new or revised score the editor calls [motion.prepare](../../memory_curator_engine/albums/motion.py) with the absolute plan workspace, edited book, trusted WAV paths in overview then day order, and a fresh private preview directory outside the plan. Optional `selections`, `captions` and `seconds` refine the draft. Defaults sample up to 24 photos per day in chapter order. The director supports one to ten days per edition. The critic rejects invalid references, missing days, changed order, sparse cuts, duplicated audio samples across tracks, clipping and extended silence. Review the proposed story against the sheets and revise it before rendering.
4. **Listening review.** Listen to each complete AAC preview and inspect `listening.json`. Only after review, put the selected `proposal.json` in `albums/book.json` and record the existing full-listen contract in `audio-review.json` for each scored MP4. For verified instrumentals use `ambience` and `zxx` through the rounded-up last millisecond. Never infer approval from the filename or the director's proposal.
5. **Render, critique and delivery.** The compiler binds score hashes, the plan, listening evidence and `compiled-critique.json`. The renderer stages cuts sequentially and copies the AAC stream. The studio verifies the decoded mix against listening evidence, frame counts, portrait dimensions, audio length, artifact set and source fingerprints. Inspect all transitions, crop safety, pacing and emotional fit. Corrections go to the editable parent plan and require a fresh review. Only a reviewed private revision is deliverable.

The automated critic checks structure and measurable media properties. The skill makes the creative judgment. Scores and private previews stay outside the published file set. No Instagram credentials are required.
