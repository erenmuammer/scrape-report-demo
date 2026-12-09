# Marketing files

- `scrape-report-demo.mp4`: 60 second demo video, 1920 x 1080, no sound, plain captions.
- `images/`: gallery images, 1600 x 1200 (4:3), PNG. `01-cover.png` is the designed cover;
  the rest are captures of the real system.
- `figures.json`: the numbers on the cover, from `evidence/`.
- `tools/`: the scripts that made all of it.

## How they were made

Everything except the cover and the title cards is a capture of the real thing:

- Shops, dashboard, report and email: the live pages on GitHub Pages, after the collector
  had run several times on GitHub Actions.
- Terminal shots: `tools/term.html` is a terminal-looking page; the commands typed into it
  run for real in the project folder (`tools/term_server.py`) and their output streams in as
  it's produced. They ran against the local copy of the shops, at the round where Kettlewick
  changes its layout.

```bash
python marketing/tools/record.py         # records every shot and edits the video to 60 s
python marketing/tools/record.py --edit  # re-edit from the recorded clips
python marketing/tools/stills.py         # gallery images
```

The video edit only cuts, speeds up the waiting, and adds captions. All output files are
re-encoded without metadata.

## Upwork sizes (checked December 2026)

From Upwork's help pages as quoted by search results (the pages themselves refused automated
access, so check the upload screen):

- Project Catalog gallery: JPG or PNG, under 10 MB, 4:3, no side over 4000 px, should look
  sharp at 1000 x 750, up to 20 images.
- Project Catalog video: MP4 under 100 MB, up to 60 s on the help page (a blog post says 90 s).
  The video here is 60 s, so it fits both.
- Portfolio: images recommended 1000 x 750, max 4000 x 4000, video up to 100 MB.
