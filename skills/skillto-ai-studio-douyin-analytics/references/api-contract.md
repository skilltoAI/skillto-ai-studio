# Creator Douyin MCP contract

The client uses `Authorization: Bearer ${environment-specific Creator API key}` and never
accepts a Session cookie for MCP calls. The endpoint is `/api/skillto-v2/creator-mcp`.

| Operation | MCP tool | Scope |
|---|---|---|
| Create account | `douyin_create_account` | `douyin.account:write` |
| List accounts | `douyin_list_accounts` | `douyin.account:read` |
| Update/delete account | `douyin_update_account`, `douyin_delete_account` | `douyin.account:write` |
| Submit/read sync batch | `douyin_sync_batch`, `douyin_get_sync_batch` | `douyin.analytics:write`, `douyin.analytics:read` |
| Read summary | `douyin_get_summary` | `douyin.analytics:read` |
| Read videos | `douyin_list_videos` | `douyin.analytics:read` |
| Read curve/trend/transcript | `douyin_get_video_curve`, `douyin_get_video_trend`, `douyin_get_video_transcript` | `douyin.analytics:read` |
| Upload/read media | `douyin_upload_media`, `douyin_create_media_upload`, `douyin_upload_media_part`, `douyin_complete_media_upload`, `douyin_get_media_url` | `douyin.media:write`, `douyin.media:read` |

Batch fields are `batch_uuid`, `client_device_uuid`, `schema_version`,
`base_cursor`, and `mutations[]`. Every mutation has `mutation_uuid`,
`entity_uuid`, `entity_type`, `operation`, `row_version`, `occurred_at`, and
`payload`. Do not send `tenant_id`, owner fields, database ids, cookies, or local
paths. The server returns accepted/already_processed/conflicts/rejected and a
cursor only after commit.

The shared Node stdio bridge exposes the same remote `douyin_*` tools and does not bypass scopes.
The old Python `mcp` subcommand is retired.

## Legacy compatibility

The backend may keep `/api/skillto-v2/creator-agent/douyin/*` for a compatibility window. Child Skills, AI Hosts, and client LLMs should call the MCP tools above instead of composing REST URLs.
