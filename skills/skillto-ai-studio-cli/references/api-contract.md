# Creator Generation MCP contract

MCP endpoint: `/api/skillto-v2/creator-mcp`.

Every request uses `Authorization: Bearer skap_...`. Creation requests must also send a unique `idempotency_key` in tool arguments. The MCP server validates the current Key, creator ownership, media module scope, and FMS UUID policy before calling the existing V2 runtime.

| Intent | MCP tool | Legacy REST compatibility | Charges points? |
|---|---|---|---|
| List authorized models | `generation_list_models` | `GET /frontend-models?type=image|video|audio|text` | No |
| Calculate estimate | `generation_quote` | `POST /quotes` | No |
| Create image task | `generation_image` | `POST /tasks` | Existing BMS reservation |
| Create video task | `generation_video` | `POST /tasks` | Existing BMS reservation |
| Create audio task | `generation_audio` | `POST /tasks` | Existing BMS reservation |
| Text synchronous response | `generation_text` | `POST /responses/sync` | Existing BMS reservation; result includes the same `task_id` |
| Read/cancel task | `generation_get_task`, `generation_cancel_task` | `GET /tasks/:task_id`, `POST /tasks/:task_id/cancel` | Cancellation follows existing refund rules |
| Read text response/events | `generation_get_task` | `GET /responses/:response_id` | Compatibility event replay; use task lookup as the canonical status/result contract |

## Canonical request

Use the catalog entry's `frontend_model_schema_uuid` as `request.frontend_model_id`. Select the capability from `capability_type_codes` and options from the model's input schema. The outer arguments carry the stable idempotency key and the quoted batch UUID. See [CLI flags and examples](generation.md).

```json
{
  "idempotency_key": "stable-key-for-this-operation",
  "batch_uuid": "quoted-batch-uuid",
  "request": {
    "request_id": "caller-generated-request-id",
    "frontend_model_id": "frontend-model-schema-uuid",
    "capability": "fms-declared-capability",
    "prompt_text": "requested result",
    "connected_inputs": {
      "text_inputs": [],
      "image_inputs": [],
      "video_inputs": [],
      "audio_inputs": []
    },
    "generation_options": {}
  }
}
```

Use string entries for connected texts and objects containing `url` and optional `mime_type` for connected media. URLs must be authorized, server-readable resources. Submit the same `request` and `idempotency_key` in each item of `billing_quote_batch` together with `tool`. Read the quoted batch or final settlement with `billing_get_batch_receipt`. The selected route UUID, when present, belongs in `request.metadata.studio_route_uuid`.

The submission performs the server-side atomic balance check and reservation. Handle `insufficient_points` from that call. Successful completion settles the actual cost, while failed or cancelled work follows the existing refund path.

## Prompt references from `/drawing`

When a generation request originates from a drawing graph, preserve the same reference contract as the UI. An edge is directed `source_node_uuid -> target_node_uuid`; only connected, same-owner source nodes can become references of the target generator. Use `{{image_1}}`/`{{image_2}}` for `imageListOrder`, and persist mixed references as `{{mixed_1}}`/`{{mixed_2}}` in `mixedListOrder`. The server converts mixed tokens to typed `{{image_n}}`, `{{video_n}}`, `{{text_n}}`, or `{{audio_n}}` tokens before calling the FMS. Connected inputs are always submitted in `connected_inputs`, even when the prompt has no token. Deleting or reordering an edge/material rewrites duplicate and subsequent indices server-side; clients and MCP must not use database IDs or invent `{{node_uuid}}` tokens.

Example drawing-layer mixed prompt before translation to the canonical request:

```json
{
  "prompt_text": "Reveal {{image_1}} with motion from {{video_1}}; use {{text_1}} and {{audio_1}}.",
  "connected_inputs": {
    "text_inputs": [{"asset_uuid":"asset_text_01J","text":"产品旁白"}],
    "image_inputs": [{"asset_uuid":"asset_image_01J","url":"https://assets.skillto.ai/u/.../image.png"}],
    "video_inputs": [{"asset_uuid":"asset_video_01J","url":"https://assets.skillto.ai/u/.../video.mp4"}],
    "audio_inputs": [{"asset_uuid":"asset_audio_01J","url":"https://assets.skillto.ai/u/.../music.mp3"}]
  }
}
```

For Studio visual workflow editing and asset binding, use `skillto-ai-studio-workflow-mcp`.

Every V2 invocation creates one server-generated `task_id` (`bms_...`) in `model_runtime_tasks`. Media task creation returns it immediately; text responses include it. Clients should use `generation_get_task` for the uniform polling/status contract. `response_id` only remains for legacy text event replay compatibility.
