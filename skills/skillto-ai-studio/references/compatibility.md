# Client compatibility and dependencies

All folders use the Agent Skills `SKILL.md` format. Current Codex uses
`~/.agents/skills/` or project `.agents/skills/`; the installer retains explicit
`--codex-legacy` support for `$CODEX_HOME/skills` / `~/.codex/skills` deployments.
Claude Code uses `~/.claude/skills/`, project `.claude/skills/`, or
the plugin's `skills/` directory. In a Claude plugin, invoke the parent as
`/skillto-ai-studio:skillto-ai-studio`; direct installation uses `/skillto-ai-studio`. Codex uses
`$skillto-ai-studio`. The children remain siblings in every mode.

Resolve `<skill-root>` below to the actual loaded child directory. Examples
that mention `.codex/skills` show a Codex installation, not a required location.
Codex `agents/openai.yaml` UI metadata is optional and may be ignored by Claude.
Do not add a second copy of the same suite through another installation method.

Read the [installation guide](installation.md), [rename migration](rename-migration.md), and [per-child setup recipes](child-setup.md)
before deploying. The latter separates independent capabilities from maintainer-only deployments.

## Capability requirements

| Child | Additional requirements and limits |
| --- | --- |
| `skillto-ai-studio-style-library` | Offline Markdown lookup of 14 styles needs no service, runtime or MCP. Implementation guidance lists optional Remotion, Motion, SVG and Three.js routes; consult the project's actual versions and discover installed tools before production. Referenced projects are not bundled or claimed to have been runtime-tested. Studio template CRUD and execution remain with `skillto-ai-studio-motion`. |
| `skillto-ai-studio-character-card` | Prompt authoring itself needs no generation backend. Editing a SaaS node requires Creator MCP and its current node schema. |
| `skillto-ai-studio-douyin-xhs-crawler` | Studio CLI for public collection; local managed Chrome plus Python Scrapling for the browser path; official Douyin CLI only for its available operations. |
| `skillto-ai-studio-social-publishing` | Local Studio managed Chrome with an authorized platform profile, Scrapling for data extraction, and verified upload controls or a visible file picker. |
| `skillto-ai-studio-douyin-analytics` | Python 3.10+ for offline normalization. Managed Studio browser for live data and the Studio CLI for explicitly authorized Creator MCP sync. |
| `skillto-ai-studio-tiktok-crawler` | Python, its `scripts/requirements.txt`, supported browser and separately configured authorized TikTok session. Analysis modules can run independently of collection. |
| `skillto-ai-studio-workbench` | Current product overlays a branded two-destination preview/range editor on the user-verified Cat Catch engine (GPL attribution retained). Requires explicitly selected upstream source, Chrome, and local FFmpeg for ordinary MP4/WebM clip exports. Browser-only clips use a separate export store; workbench sync transfers media bytes to the shared service, writes processed breakdown records, then opens/reuses the workspace tab. Automatic pairing, no user-entered port/token. Earlier experimental client retained separately. |
| `skillto-ai-studio-table` | Stdio MCP core uses Python standard library. Register `python <skill-root>/scripts/server.py` in the client's MCP configuration and set `SKILLTO_TABLE_ROOT` outside the installation. Remote mode additionally needs the configured endpoint and protected key file. Full HTTP Studio is not self-contained: it requires external `douyin_tracker.review_web`, research-page resources and adaptation of legacy paths. The Windows launcher needs that service; its EXE and local config are not distributed. |
| `skillto-ai-studio-today` | 使用已配对的 STASS MCP。直接或经受管中继连接时，先发现 `today_action`、`team_action`、`stass_resolve`。工作台负责 SQLite、修订、历史与媒体。 |
| `skillto-ai-studio-assets` | Running STASS with the discovered `ai_assets_action` MCP tool. Verify `list_topics` and personal CRUD actions, which are unavailable in older builds. Public Feishu playback needs Playwright, Chromium or Chrome, an anonymous context and network access. Intake preserves the existing production and publication boundaries. |
| `skillto-ai-studio-motion` | Running Studio HTTP service for library and queued tasks. Package inspection uses Python standard library. The pinned public Kinetic Tech adapter needs Python 3.11+, declared scientific/audio packages, Node.js 22+, Chrome, full FFmpeg and ffprobe. Personal envelopes and unknown renderers remain inspection-only. No credential migration or source-run-count fabrication. |
| `skillto-ai-studio-private-ai` | Paired Studio table client, Python 3.11+ and separately provisioned `skillto-int-skill-product` including its private operations contract. Public posters also require authorized website CLI media upload. |
| `skillto-ai-studio-reports` | Table HTTP service on loopback port 8880, separately provisioned Metabase and PostgreSQL; follow the table child's `reporting/README.md`. Installing skills does not start those services or import the maintainer's datasets. |
| `skillto-ai-studio-rewrite` | Running table HTTP service for manuscript CRUD. Speech sources need ASR/OCR. The voice button requires the external `xiaoyu-voice` deployment; its documented Windows paths are maintainer-specific. |
| `skillto-ai-studio-source-analysis` | Paired STASS MCP for Video Production projects, manuscripts and media. Authorized playback/download, ASR and subtitle OCR depend on the workstation and selected source. |
| `skillto-ai-studio-qwen38-media-analysis` | Bundled client targets the maintainer's LAN endpoint `192.168.3.188:8080`. Credentials use `QWEN38_API_KEY`. Endpoint/model are embedded deployment constants, not CLI overrides. External machines must adapt the deployment explicitly. Frame extraction uses FFmpeg/ffprobe or OpenCV fallback. |
| `skillto-ai-studio-workflow-mcp` | Connect `@skilltoai/creator-mcp` via the child's documented remote endpoint or stdio bridge; use a protected API key with the needed scopes. Discover tools in the active host. |
| `skillto-ai-studio-video-overlay-removal` | Local MiniMax-Remover on Windows x64 with NVIDIA CUDA, Python 3.11, and FFmpeg/FFprobe. Runtime and non-commercial weights are installed separately. |
| `skillto-ai-studio-video-replica` | Node.js 22+, FFmpeg/FFprobe and the Studio CLI sibling. |
| `skillto-ai-studio-social-collection` | Studio CLI sibling and collection tools enabled on SkillTo.ai. |
| `skillto-ai-studio-cli` | Run the bundled Creator MCP CLI with Node.js 22+. The production key comes from `SKILLTO_CREATOR_API_KEY`. Windows supports hidden setup with user environment persistence. macOS and Linux use inherited environment variables. |
| `skillto-ai-studio-video-generation` | Standalone video generation through the same bundled CLI. Requires a Creator key with access to the selected model. |
| `skillto-ai-studio-audio-generation` | Standalone audio generation through the same bundled CLI. Requires a Creator key with access to the selected model. |
| `skillto-ai-studio-seedaudio15` | Timed prompts work offline. WAV production uses audio-generation, the Creator CLI, Node.js 22+, Seed Audio 1.5 access, FFprobe and FFmpeg. |
| `skillto-ai-studio-image-generation` | Standalone image generation through the same bundled CLI. Requires a Creator key with access to the selected model. |
| `skillto-ai-studio-text-generation` | Standalone text generation through the same bundled CLI. Requires a Creator key with access to the selected model. |
| `skillto-ai-studio-depth-gray-replica` | Authorized platform collection, FFmpeg, frame inspection; optional `scrapling`/`scrapling-stream` for supported acquisition. Its executable boundary is acquisition and analysis. |
| `skillto-ai-studio-depth-gray-workflow` | Collection/analysis dependencies, external `make-expression-depth-video` skill and working depth backend, FFmpeg, Creator MCP. Missing depth backend blocks depth production. |
| `skillto-ai-studio-h3-workflow` | Platform collection, frame analysis, character-card child, Creator MCP and an available H3 model. Paid execution retains the child's authorization boundary. |
| `skillto-ai-studio-ip-store` | The required external `scrapling` workflow, authorized video, FFmpeg/frame analysis and reference-based generation and editing. Prefer Codex’s built-in `imagegen` and `image_gen`. Hosts without that capability use the Creator generation child and the workflow child’s reference upload tools. Table child is optional for report-table display. |
| `skillto-ai-studio-talking-head-edit` | External `hyperframes`, relevant Remotion skills and runtime, and `video-talkcraft` recipes. Preserve its storyboard/style confirmation gates. |
| `skillto-ai-studio-ip-storyboard` | Requires a paired STASS MCP with material-storyboard actions for delivery. Reference breakdown and new media use the corresponding available tools and authorization. Existing materials and gaps are organized in the storyboard table. |
| `skillto-ai-studio-xiaoyu-cover` | Prefer Codex’s built-in `imagegen` and `image_gen`. Hosts without that capability use the Creator generation child and the workflow child’s reference upload tools. Video mode additionally needs collection, FFmpeg/OpenCV/Pillow and ASR as applicable. Brand references are bundled; authorization to reuse the brand is separate. |

These are installation and capability boundaries, not automatic authorization
for collection, paid generation, remote mutation, or publication. Use each
child's detailed setup references only for the selected task. If a required
tool exists only in another host, report the missing capability; do not claim
that loading the skill made the tool available.

## Host documentation

- [Codex skill locations](https://developers.openai.com/codex/skills/)
- [Agent Skills format](https://agentskills.io/specification)
- [Claude Code skill locations and invocation](https://code.claude.com/docs/en/skills)
- [Claude Code plugin layout](https://code.claude.com/docs/en/plugins-reference)
- [Claude Code marketplaces](https://code.claude.com/docs/en/plugin-marketplaces)
