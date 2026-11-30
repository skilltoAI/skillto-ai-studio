# APIKEY.FAN runner

Requires Python 3.10+ and a key from APIKEY.FAN's Codex Pro (external) image group. Set `IMAGE_GEN_API_KEY` for the local process or Windows user. Keep its value out of Git, project files and terminal history. In PowerShell, a hidden prompt can set the current user's value:

```powershell
$studioImageKey = Read-Host 'APIKEY.FAN image key' -AsSecureString
$studioKeyValue = [System.Net.NetworkCredential]::new('', $studioImageKey).Password
[Environment]::SetEnvironmentVariable('IMAGE_GEN_API_KEY', $studioKeyValue, 'User')
Remove-Variable studioKeyValue
Remove-Variable studioImageKey
```

The Windows runner checks the current user's environment when a running host has not inherited the variable. On other platforms, have the calling process inherit `IMAGE_GEN_API_KEY`.

Resolve the script path from the loaded skill directory. These examples run from that directory:

```text
python -B scripts/image_gen.py --dry-run generate --prompt "Minimal ceramic cup" --out output/imagegen/cup.png
python -B scripts/image_gen.py generate --prompt "Minimal ceramic cup" --out output/imagegen/cup.png
python -B scripts/image_gen.py generate --image style.png --prompt "New cup with Image 1's lighting" --out output/imagegen/cup-style.png
python -B scripts/image_gen.py edit --image cup.png --image swatch.png --prompt "Use Image 2's glaze on Image 1. Preserve the cup and scene." --out output/imagegen/cup-v2.png
python -B scripts/image_gen.py --dry-run generate-batch --input jobs.jsonl
```

Use `--size WIDTHxHEIGHT` for explicit dimensions. Default `1024x1024` is 1K. For wide or tall 1K compositions, examples include `1024x768` and `768x1024`. Set higher resolution only on request. `--quality` accepts `auto`, `low`, `medium`, and `high`. Supply each ordered input with its own `--image` flag. Supported local input types are PNG, JPEG and WebP. The output is PNG.

Each batch line defines one billed request. Relative input and output paths resolve from the manifest directory. Optional keys `size`, `quality`, `background`, and `images` use the same defaults as single requests.

```jsonl
{"prompt":"Minimal white ceramic cup","out":"output/imagegen/cup.png"}
{"prompt":"Preserve Image 1's shape and use a blue glaze","images":["source.png"],"out":"output/imagegen/cup-blue.png"}
```

Specify the global `--overwrite` flag before the command only when replacement was requested. A batch stops on its first error and preserves earlier results. Resume with a manifest containing only unfinished jobs. For an interrupted submission, check the provider before deliberately sending it again.

The runner pins `gpt-image-2.6-sunburst` and the HTTPS endpoint `api.apikey.fan`. Text-only jobs send JSON to `/v1/images/generations`. Jobs with local images send multipart to `/v1/images/edits` using repeated `image` fields. Both request `stream: true`, `n=1`, and `response_format=b64_json`. The runner saves the final result, skipping partial images, and reports HTTP or transport failures. [Model and key guide](https://apikey.fan/docs/image-gen) · [Image API examples](https://apikey.fan/docs/api-scripts)

## Transparent PNG

Use `--background transparent` and describe the needed transparency in the prompt. For a clean cutout, specify clear margins, fully transparent pixels outside the subject, and the desired opacity inside it. Exclude shadows and glow when the image will be composited on another background.

```text
python -B scripts/image_gen.py generate --background transparent --prompt "Square canvas with one centered solid red star. Opaque star, transparent background, crisp edges, no shadow or glow." --out output/imagegen/star.png
```

The runner checks that the PNG has transparency information. For delivery, decode the alpha and verify that the intended background region has pixels with alpha 0. Inspect the edges and subject opacity against both light and dark backgrounds. Check the decoded dimensions and report a size mismatch, especially when an exact canvas was requested. Preserve the original PNG and its alpha.

On 2026-11-30, two live text-to-image requests with `size=1024x1024` and `background=transparent` returned RGBA PNGs. The mug was `1536x1024` with about 66% fully transparent pixels and a soft halo. The square star was `1254x1254` with about 78% fully transparent pixels and minor edge artifacts. The four corners of both outputs had alpha 0. Native alpha is verified for text-to-image. Exact dimensions and edge quality need per-image checks. Transparency through the edits endpoint has yet to be tested.

If Pillow is available, this local check reports decoded dimensions and alpha values. With 8-bit alpha, 0 means fully transparent and 255 means fully opaque.

```text
python -c "from PIL import Image; import sys; im = Image.open(sys.argv[1]).convert('RGBA'); a = im.getchannel('A'); w, h = im.size; print(im.size, a.getextrema(), a.histogram()[0], [a.getpixel(p) for p in [(0,0),(w-1,0),(0,h-1),(w-1,h-1)]])" output/imagegen/star.png
```
