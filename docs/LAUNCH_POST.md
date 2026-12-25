# Building MemoryCurator in a week

I came back from Bali with my engineering friends and 1,004 photos and videos scattered across phones, a GoPro and files from tour companies.

I wanted a photo album, a few Instagram reels and a documentary. When I opened the folder, I knew I’d probably never get around to making them.

Could an AI coding tool help me build something that could tell the story of our trip in under a week?

I spent a few hours a day on vacation building the first version of MemoryCurator with OpenAI Codex and a $100 subscription.

The hardest part was deciding which moments belonged in each edit.

- A rafting reel needs the biggest rapids, even if the camera shakes.
- The ATV ride needs the tunnel, the mud, the water crossings and the laughs at the end.
- A group photo might deserve a full album page.
- A conversation by the river might carry a whole documentary chapter.

Those choices shaped the software. Python, OpenCV, FFmpeg and ImageHash help sort the footage, find duplicates, measure quality and render the edits. The agent reviews the scenes, plans different stories and checks the actual output. The reports let me trace a bad cut back to the original clip.

The biggest lesson for me was how much product thinking goes into a seemingly simple request like “make me a reel.” I had to decide where a rule would work, where judgment mattered and how I’d know if the system missed a moment.

![How MemoryCurator goes from a trip folder to reviewed editions](MemoryCurator_Flow_Diagram.png)

Explore the [MemoryCurator repository](https://github.com/arunwagle/MemoryCuratorRepo) or read the [project story](MEMORYCURATOR_PROJECT_STORY.md).

What part of your own life would you build an AI tool to help with?

*I used a language model to polish this post. The project and design decisions are my own.*

#AI #OpenAICodex #SoftwareArchitecture #Python #ProductDesign #GenerativeAI
