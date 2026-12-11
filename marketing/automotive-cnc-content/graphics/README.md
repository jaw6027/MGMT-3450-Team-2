# Automotive CNC post graphics

Four finished, single-image feed adaptations of the written campaign, created December 10, 2026. Open [the preview gallery](index.html) to see each image with its caption and download link. [Plain-text captions and alt text](captions.txt) and a [structured post manifest](posts.json) are included.

| Platform | Draft ID | Image |
|---|---|---|
| LinkedIn | LI-01 | [Clearer requirements](assets/linkedin-01-clearer-requirements.png) |
| LinkedIn | LI-02 | [RFQ checklist](assets/linkedin-02-rfq-checklist.png) |
| Instagram | IG-02 | [Before you ask: how much?](assets/instagram-02-rfq-preparation.png) |
| Instagram | IG-04 | [Small component, big requirements](assets/instagram-04-small-component.png) |

The LinkedIn artwork is landscape; Instagram artwork is portrait. These are finished standalone posts, not full exports of every slide or all sixteen written drafts. Captions are taken from the matching source drafts. Review the crop in the platform composer before posting. No profile interface, fake comments, or invented engagement are embedded in the upload files.

Green, cream, charcoal, metallic component details, and bold type carry forward the SAIF project theme. Brand lettering is a generated concept treatment, not an exact reproduction of the supplied logo. Images were generated using the built-in image tool; [the exact prompts](generation-prompts.json) are retained. Files are original outputs, without resampling or retouching. Generated text and artwork were visually reviewed.

These remain unpublished classroom concepts. Illustrative components do not depict proven SAIF output. Automotive CNC capability and positioning must be confirmed before public use. The RFQ-message call to action requires the checklist and an assigned responder; use the educational checklist in the parent plan. No confidential drawings should be collected through public comments or social messages.

To regenerate the gallery, caption text, and manifest from the source Markdown and existing PNGs:

```powershell
node marketing/automotive-cnc-content/graphics/build.mjs
```

This rebuild does not generate or alter the images.
