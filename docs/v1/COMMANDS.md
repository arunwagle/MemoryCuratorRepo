# V1 manual commands

These examples use the compatibility environment. For a private V2 production see the [shared launcher guide](../trip-editions.md).

## Optional manual workflow

Use one private workspace per trip. Run from the project root with the project environment active. Replace Ridge with the same name for every command. Photo and video inputs can live in separate directories.

### Make two photo books

```sh
memory-curator album-builder --trip Ridge --photos "/path/to/photos"
memory-curator album-builder --trip Ridge
memory-curator album-builder --trip Ridge --execute
```

The first command scans subdirectories and creates `.hikes/Ridge/albums/book.json`. The second checks the selection. The last writes `short.pdf` and `complete.pdf` there after both renders succeed. Originals stay in place. The first command protects an existing plan. Use a fresh workspace for another automatic proposal, or edit the saved plan to include newly added files.

The initial proposal uses local capture dates, an Undated chapter when needed, image contrast and detail, and within-day perceptual similarity. Each day contributes up to six highlights from different parts of the day. A face is optional. The complete edition includes all retained photos. Review borderline shots, screenshots, faces, landmark names and cover framing before sharing. The `review` list contains omitted filenames. No photo is deleted.

For an editorial pass, set the title, subtitle, author and cover in the JSON. Use paths relative to root. The collage uses a tall left photo, a wide upper right photo and two lower right photos. In each edition, order the chapters as desired. Give each chapter a title, an optional chapter label and caption, and a list of photos. A gallery preserves the full frame. Feature pages fit one image beside a caption. Wide pages crop one image above a caption. Trio and spread crop three photos into equal columns or one large and two stacked photos. The cover and short selections must also occur in the complete edition. Each edition uses a photo only once inside the book.

```json
{
  "layout": "feature",
  "chapter": "DAY 1",
  "title": "At the lake",
  "caption": "The trail came out of the trees just above the water.",
  "photos": ["day1/lake.jpg"]
}
```

### Make video edits from the same trip

Follow the [story discovery and editing guide](../hike-stories.md) to review evidence, pick stories and prepare a recipe per edit. Use a separate recipe folder per version because each renderer writes its results next to the recipe.

```sh
memory-curator discover-stories --trip Ridge --input "/path/to/videos" --prepare
memory-curator discover-stories --trip Ridge
memory-curator reel-builder --trip Ridge --recipe .hikes/Ridge/pilots/day1/edit.json
memory-curator reel-builder --trip Ridge --recipe .hikes/Ridge/pilots/day1/edit.json --execute
memory-curator documentary-builder --trip Ridge
memory-curator documentary-builder --trip Ridge --story "Reviewed title" --execute
```

A reel dry run validates the shot sequence. Recipes with a master use the cinematic renderer. Other recipes use the portrait or landscape renderer. For a single film across days, choose an exact title from the documentary proposals. Inspect the [film quality report](../hike-stories.md#check-the-finished-film-and-clean-obstructed-shots) before publishing. Album selections, reel shots and film treatments are independently editable.
