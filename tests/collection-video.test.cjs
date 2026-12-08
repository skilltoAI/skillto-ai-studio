const { test } = require("node:test");
const assert = require("node:assert/strict");
const { mkdtemp, readFile, readdir, rm } = require("node:fs/promises");
const { tmpdir } = require("node:os");
const { join } = require("node:path");

test("video download skips bad candidates, rejects unsafe redirects and preserves existing files", async t => {
    const { prepareVideoDownload } = await import("../skills/skillto-ai-studio-cli/scripts/collection-video.mjs");
    const directory = await mkdtemp(join(tmpdir(), "studio-video-"));
    t.after(() => rm(directory, { recursive: true, force: true }));
    const target = join(directory, "video.mp4");
    const base = "https://cdn.zjcdn.com/";
    const valid = Buffer.from("00000010667479706d70343200000000000000086d646174", "hex");
    const replies = {
        redirect: () => new Response(null, { status: 302, headers: { location: "https://127.0.0.1/video" } }),
        bad: () => new Response("invalid bytes", { headers: { "content-type": "video/mp4" } }),
        partial: () => new Response(valid, { status: 206, headers: { "content-type": "video/mp4" } }),
        good: () => new Response(valid, { headers: { "content-type": "video/mp4", "content-length": valid.length } })
    };
    const fetch = t.mock.method(globalThis, "fetch", (url, options) => {
        assert.ok(url.startsWith(base));
        assert.equal(options.redirect, "manual");
        assert.deepEqual(options.headers, { Referer: "https://www.douyin.com/" });
        return replies[url.slice(base.length)]();
    });
    const result = (...paths) => ({
        status: "succeeded",
        records: [{
            aweme_id: "7712903004462009663",
            media_status: "available",
            media: paths.map(path => ({ url: base + path, mime_type: "video/mp4" }))
        }]
    });

    const download = await prepareVideoDownload(target);
    await assert.rejects(download(result("redirect", "bad", "partial")), /完整 MP4/);
    assert.deepEqual(await readdir(directory), []);
    const saved = await download(result("bad", "good"));
    assert.deepEqual(saved, { aweme_id: "7712903004462009663", video_file: target, bytes: valid.length });
    assert.deepEqual(await readFile(target), valid);
    assert.deepEqual(await readdir(directory), ["video.mp4"]);
    assert.equal(fetch.mock.calls.length, 5);
    await assert.rejects(prepareVideoDownload(target), /目标文件已存在/);
});
