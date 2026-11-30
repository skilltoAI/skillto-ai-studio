---
name: skillto-ai-studio-imagegen
description: "Generate or edit raster images when the task benefits from AI-created bitmap visuals such as photos, illustrations, textures, sprites, mockups, or transparent-background cutouts. Use when Codex should create a brand-new image, transform an existing image, or derive visual variants from references, and the output should be a bitmap asset rather than repo-native code or vector. Do not use when the task is better handled by editing existing SVG/vector/code-native assets, extending an established icon or logo system, or building the visual directly in HTML/CSS/canvas."
---

# Image Generation Skill

Generates or edits images for the current project (for example website assets, game assets, UI mockups, product mockups, wireframes, logo design, photorealistic images, or infographics).

## Execution and output

Resolve [the bundled runner](scripts/image_gen.py) from this skill directory. All generations, reference-guided generations and edits use [APIKEY.FAN](https://apikey.fan/docs/image-gen) with `gpt-image-2.6-sunburst`, defaulting to 1K (`1024x1024`). The runner reads `IMAGE_GEN_API_KEY` from the process or the current Windows user. Report failures without switching provider or model. An interrupted request may already have been billed.

Save to the user's requested destination. Use the workspace for project assets and `output/imagegen/` for standalone results or previews. Use versioned filenames for existing outputs unless replacement was requested.

## When to use
- Generate a new image (concept art, product shot, cover, website hero)
- Generate a new image using one or more reference images for style, composition, or mood
- Edit an existing image (inpainting, lighting or weather transformations, background replacement, object removal, compositing, transparent background)
- Produce many assets or variants for one task

## When not to use
- Extending or matching an existing SVG/vector icon set, logo system, or illustration library inside the repo
- Creating simple shapes, diagrams, wireframes, or icons that are better produced directly in SVG, HTML/CSS, or canvas
- Making a small project-local asset edit when the source file already exists in an editable native format
- Any task where the user clearly wants deterministic code-native output instead of a generated bitmap

## Decision tree

Think about two separate questions:

1. **Intent:** is this a new image or an edit of an existing image?
2. **Execution strategy:** is this one asset or many assets/variants?

Intent:
- If the user wants to modify an existing image while preserving parts of it, treat the request as **edit**.
- If the user provides images only as references for style, composition, mood, or subject guidance, treat the request as **generate**.
- If the user provides no images, treat the request as **generate**.

- Inspect input images and label them in request order. The runner takes local files.
- Text prompts use the generations endpoint. References and edit targets both use the multipart edits endpoint.
- Run one request per asset or variant. Use the batch runner for multiple independently specified requests.

Assume the user wants a new image unless they clearly ask to change an existing one.

## Workflow

1. Use the APIKEY.FAN runner and decide between generation and edit.
2. Decide whether the result is for preview or a project, and whether the task needs one asset or a batch.
3. Collect the prompts, verbatim text, constraints, and images. Label every image as an edit target, reference, or supporting insert.
4. Inspect the local images with the host viewer before using them. Use the runner for requested raster artwork and use repo-native assets for edits to an existing vector or icon system.
5. Preserve specific prompts and normalize their structure. Add detail to generic prompts only when it materially improves the result.
6. Submit using the default 1K size. For a requested aspect ratio, choose matching dimensions in the 1K tier. Increase the resolution only if requested.
7. For transparent output, request transparency in the prompt and use `--background transparent`. Sunburst has returned genuine alpha in live text-to-image tests. Follow the [transparent PNG acceptance checks](references/cli.md#transparent-png) before delivery. Preserve the PNG alpha and report unexpected dimensions, halos, and subject opacity when they affect the intended use.
8. Inspect the subject, style, composition, exact text, and edit invariants. Iterate with a single targeted change and re-check.
9. Render preview outputs inline. For project assets, save to the workspace, update consuming references where applicable, and persist all requested final assets. Respect any user-specified destination and use versioned names unless the user requested replacement.
10. Report the final paths, prompt or prompt set, provider, and model.

## Prompt augmentation

Reformat user prompts into a structured, production-oriented spec. Make the user's goal clearer and more actionable, but do not blindly add detail.

Treat this as prompt-shaping guidance, not a closed schema. Use only the lines that help, and add a short extra labeled line when it materially improves clarity.

### Specificity policy

Use the user's prompt specificity to decide how much augmentation is appropriate:

- If the prompt is already specific and detailed, preserve that specificity and only normalize/structure it.
- If the prompt is generic, you may add tasteful augmentation when it will materially improve the result.

Allowed augmentations:
- composition or framing hints
- polish level or intended-use hints
- practical layout guidance
- reasonable scene concreteness that supports the stated request

Not allowed augmentations:
- extra characters or objects that are not implied by the request
- brand names, slogans, palettes, or narrative beats that are not implied
- arbitrary side-specific placement unless the surrounding layout supports it

## Use-case taxonomy (exact slugs)

Classify each request into one of these buckets and keep the slug consistent across prompts and references.

Generate:
- photorealistic-natural — candid/editorial lifestyle scenes with real texture and natural lighting.
- product-mockup — product/packaging shots, catalog imagery, merch concepts.
- ui-mockup — app/web interface mockups and wireframes; specify the desired fidelity.
- infographic-diagram — diagrams/infographics with structured layout and text.
- scientific-educational — classroom explainers, scientific diagrams, and learning visuals with required labels and accuracy constraints.
- ads-marketing — campaign concepts and ad creatives with audience, brand position, scene, and exact tagline/copy.
- productivity-visual — slide, chart, workflow, and data-heavy business visuals.
- logo-brand — logo/mark exploration, vector-friendly.
- illustration-story — comics, children’s book art, narrative scenes.
- stylized-concept — style-driven concept art, 3D/stylized renders.
- historical-scene — period-accurate/world-knowledge scenes.

Edit:
- text-localization — translate/replace in-image text, preserve layout.
- identity-preserve — try-on, person-in-scene; lock face/body/pose.
- precise-object-edit — remove/replace a specific element (including interior swaps).
- lighting-weather — time-of-day/season/atmosphere changes only.
- background-extraction — transparent background / clean cutout. Require actual PNG transparency.
- style-transfer — apply reference style while changing subject/scene.
- compositing — multi-image insert/merge with matched lighting/perspective.
- sketch-to-render — drawing/line art to photoreal render.

## Shared prompt schema

Use the following labeled spec as shared prompt scaffolding for all requests:

```text
Use case: <taxonomy slug>
Asset type: <where the asset will be used>
Primary request: <user's main prompt>
Input images: <Image 1: role; Image 2: role> (optional)
Scene/backdrop: <environment>
Subject: <main subject>
Style/medium: <photo/illustration/3D/etc>
Composition/framing: <wide/close/top-down; placement>
Lighting/mood: <lighting + mood>
Color palette: <palette notes>
Materials/textures: <surface details>
Text (verbatim): "<exact text>"
Constraints: <must keep/must avoid>
Avoid: <negative constraints>
```

Notes:
- `Asset type` and `Input images` are prompt scaffolding, not dedicated CLI flags.
- `Scene/backdrop` describes the visual setting. The CLI `--background` option requests output transparency.
- Keep execution controls separate from the visual prompt.

Augmentation rules:
- Keep it short.
- Add only the details needed to improve the prompt materially.
- For edits, explicitly list invariants (`change only X; keep Y unchanged`).
- If any critical detail is missing and blocks success, ask a question; otherwise proceed.

## Examples

### Generation example (hero image)
```text
Use case: product-mockup
Asset type: landing page hero
Primary request: a minimal hero image of a ceramic coffee mug
Style/medium: clean product photography
Composition/framing: wide composition with usable negative space for page copy if needed
Lighting/mood: soft studio lighting
Constraints: no logos, no text, no watermark
```

### Edit example (invariants)
```text
Use case: precise-object-edit
Asset type: product photo background replacement
Primary request: replace only the background with a warm sunset gradient
Constraints: change only the background; keep the product and its edges unchanged; no text; no watermark
```

## Prompting best practices
- Structure prompt as scene/backdrop -> subject -> details -> constraints.
- Include intended use (ad, UI mock, infographic) to set the mode and polish level.
- Use camera/composition language for photorealism.
- Only use SVG/vector stand-ins when the user explicitly asked for vector output or a non-image placeholder.
- Quote exact text and specify typography + placement.
- For tricky words, spell them letter-by-letter and require verbatim rendering.
- For multi-image inputs, reference images by index and describe how they should be used.
- For edits, repeat invariants every iteration to reduce drift.
- Iterate with single-change follow-ups.
- If the prompt is generic, add only the extra detail that will materially help.
- If the prompt is already detailed, normalize it instead of expanding it.
- See [CLI and gateway contract](references/cli.md) for execution options.
- Request actual PNG transparency and preserve alpha.

More principles for this workflow: `references/prompting.md`.
Copy/paste specs for this workflow: `references/sample-prompts.md`.

## Guidance by asset type
Asset-type templates (website assets, game assets, wireframes, logo) are consolidated in `references/sample-prompts.md`.

## Reference map

- [Prompting](references/prompting.md)
- [Sample prompts](references/sample-prompts.md)
- [CLI and gateway contract](references/cli.md)

Adapted from OpenAI Codex's imagegen system skill. Execution and provider-specific instructions have been modified. See [Apache 2.0 license](LICENSE.txt).
