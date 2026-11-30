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

Use `--size WIDTHxHEIGHT` for explicit dimensions. Default `1024x1024` is 1K. For wide or tall 1K compositions, examples include `1024x768` and `768x1024`. Set higher resolution only on request. `--quality` accepts `auto`, `low`, `medium`, and `high`. Supply each ordered input with its own `--image` flag. Supported local input types are PNG, JPEG and WebP. The output is PNG. Use `--background transparent` to request alpha, and inspect the result for transparent pixels. The runner checks whether the returned PNG carries a transparency channel. Gateway acceptance of this option depends on model support.

Each batch line defines one billed request. Relative input and output paths resolve from the manifest directory. Optional keys `size`, `quality`, `background`, and `images` use the same defaults as single requests.

```jsonl
{"prompt":"Minimal white ceramic cup","out":"output/imagegen/cup.png"}
{"prompt":"Preserve Image 1's shape and use a blue glaze","images":["source.png"],"out":"output/imagegen/cup-blue.png"}
```

Specify the global `--overwrite` flag before the command only when replacement was requested. A batch stops on its first error and preserves earlier results. Resume with a manifest containing only unfinished jobs. For an interrupted submission, check the provider before deliberately sending it again.

The runner pins `gpt-image-2.6-sunburst` and the HTTPS endpoint `api.apikey.fan`. Text-only jobs send JSON to `/v1/images/generations`. Jobs with local images send multipart to `/v1/images/edits` using repeated `image` fields. Both request `stream: true`, `n=1`, and `response_format=b64_json`. The runner saves the final result, skipping partial images, and reports HTTP or transport failures. [Model and key guide](https://apikey.fan/docs/image-gen) · [Image API examples](https://apikey.fan/docs/api-scripts)
