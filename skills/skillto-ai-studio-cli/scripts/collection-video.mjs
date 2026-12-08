import { createWriteStream } from "node:fs";
import { link, lstat, mkdtemp, open, rm, stat } from "node:fs/promises";
import { dirname, extname, join, resolve } from "node:path";
import { Readable, Transform } from "node:stream";
import { pipeline } from "node:stream/promises";

const maxBytes = 512 * 1024 * 1024;
const allowedURL = /^https:\/\/(?:[a-z0-9-]+\.)+(?:douyinvod\.com|zjcdn\.com)\/[^\s\\#]+$/i;

export async function prepareVideoDownload(filename) {
    if (extname(filename).toLowerCase() !== ".mp4") throw Error("请指定 .mp4 文件路径。");
    const target = resolve(filename);
    const parent = dirname(target);
    if (!(await stat(parent)).isDirectory()) throw Error("请指定已存在的输出目录。");
    try {
        await lstat(target);
        throw Error("目标文件已存在。");
    } catch (error) {
        if (error.code !== "ENOENT") throw error;
    }

    return async result => {
        if (result.status !== "succeeded") throw Error("采集尚未成功，请查询原任务。");
        const [record] = result.records ?? [];
        if (result.records?.length !== 1 || record?.media_status !== "available" || !Array.isArray(record.media)) {
            throw Error("该作品没有可下载的 MP4。");
        }
        const dir = await mkdtemp(join(parent, ".skillto-video-"));
        const part = join(dir, "video.part");
        try {
            for (const candidate of record.media.slice(0, 8)) {
                if (candidate?.mime_type !== "video/mp4" || typeof candidate.url !== "string" ||
                    !allowedURL.test(candidate.url)) continue;
                let bytes;
                try {
                    bytes = await fetchMP4(candidate.url, part);
                } catch {
                    await rm(part, { force: true });
                    continue;
                }
                // Publish the complete file atomically without replacing an existing destination.
                await link(part, target);
                return { aweme_id: record.aweme_id, video_file: target, bytes };
            }
            throw Error("所有媒体地址均无法取得完整 MP4，请先用原任务重试。");
        } finally {
            await rm(dir, { recursive: true, force: true });
        }
    };
}

async function fetchMP4(url, destination) {
    const signal = AbortSignal.timeout(90_000);
    for (let redirects = 0; redirects <= 4; redirects++) {
        if (!allowedURL.test(url)) throw Error("unsupported CDN");
        const response = await fetch(url, {
            headers: { Referer: "https://www.douyin.com/" },
            redirect: "manual",
            signal
        });
        if ([301, 302, 303, 307, 308].includes(response.status)) {
            await response.body?.cancel();
            const location = response.headers.get("location");
            if (!location) throw Error("missing CDN redirect");
            url = new URL(location, url).href;
            continue;
        }
        const type = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
        const length = Number(response.headers.get("content-length"));
        if (response.status !== 200 || response.headers.has("content-range") || !response.body ||
            !["video/mp4", "application/octet-stream"].includes(type) || length > maxBytes) {
            await response.body?.cancel();
            throw Error("invalid MP4 response");
        }
        let bytes = 0;
        const limit = new Transform({
            transform(chunk, _encoding, callback) {
                bytes += chunk.length;
                if (bytes > maxBytes) callback(Error("MP4 exceeds size limit"));
                else callback(null, chunk);
            }
        });
        await pipeline(Readable.fromWeb(response.body), limit, createWriteStream(destination, { flags: "wx" }), { signal });
        const file = await open(destination);
        try {
            const header = Buffer.alloc(12);
            const { bytesRead } = await file.read(header);
            if (bytesRead !== header.length || header.toString("ascii", 4, 8) !== "ftyp" ||
                header.readUInt32BE(0) < 12 || bytes <= header.readUInt32BE(0) ||
                (length && !response.headers.has("content-encoding") && bytes !== length)) {
                throw Error("invalid MP4 file");
            }
        } finally {
            await file.close();
        }
        return bytes;
    }
    throw Error("too many CDN redirects");
}
