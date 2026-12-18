import { analyze, review } from "./scenes.mjs";
import { spawnSync } from "node:child_process";
import { copyFile, mkdir, readFile, writeFile, realpath } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { randomUUID } from "node:crypto";

const [action, path, input] = process.argv.slice(2);
const root = resolve(path ?? ".");
const manifest = join(root, "project.json");

function run(tool, args, capture = false) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/CREATOR_API_KEY/i.test(name)));
  const result = spawnSync(tool, args, { env, encoding: "utf8", maxBuffer:64*1024*1024, stdio: capture ? ["ignore", "pipe", "inherit"] : "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(tool + " failed");
  return result.stdout;
}

const probe = file => JSON.parse(run("ffprobe", [
  "-v", "error", "-protocol_whitelist", "file,pipe", "-show_format", "-show_streams", "-print_format", "json", file
], true));

async function asset(path) {
  if (typeof path !== "string" || isAbsolute(path)) throw new Error("Use project-relative assets");
  const base = await realpath(root);
  const file = await realpath(resolve(base, path));
  const child = relative(base, file);
  if (!child || child.startsWith("..") || isAbsolute(child)) throw new Error("Asset must be inside project");
  return file;
}

const read = name => readFile(join(root, name), "utf8").then(raw => JSON.parse(raw.replace(/^\uFEFF/, "")));
const write = (name, value) => writeFile(join(root, name), JSON.stringify(value, null, 2) + "\n", { flag: "wx" });
const valid = (n, min, max) => Number.isFinite(n) && n >= min && n <= max;

function canvas720({width, height}) {
  const short = Math.min(width, height);
  const even = n => 2 * Math.round(360 * n / short);
  if (even(Math.max(width, height)) > 8192) throw new Error("Unsupported 720p aspect ratio");
  return {width: even(width), height: even(height)};
}

async function init() {
  const data = probe(input);
  const picture = data.streams.find(stream => stream.codec_type === "video" && !stream.disposition?.attached_pic);
  const duration = Number(data.format.duration);
  if (!picture || !valid(duration, 0.001, 86400)) throw new Error("Expected a timed video source");
  await mkdir(root);
  await mkdir(join(root, "assets"));
  await copyFile(input, join(root, "assets", "reference.mp4"));
  await write("project.json", { version: 1, uuid: randomUUID(), ...canvas720(picture), fps: 30 });
  await write("timeline.json", { clips: [{ uuid: randomUUID(), source: "assets/reference.mp4", start: 0, duration }], captions: [] });
  await write("script.json", { segments: [] });
  await write("storyboard.json", { shots: [] });
}

async function timeline(override) {
  const project = await read("project.json");
  const edit = override ?? await read("timeline.json");
  if (project.version !== 1 || ![project.width, project.height].every(n => Number.isInteger(n) && n % 2 === 0 && valid(n, 2, 8192)) ||
      !Number.isInteger(project.fps) || !valid(project.fps, 1, 120) || !edit.clips?.length)
    throw new Error("Invalid project dimensions, frame rate or timeline");
  const clips = [];
  for (const shot of edit.clips) {
    if (!valid(shot.start, 0, 86400) || !valid(shot.duration, 1 / project.fps, 86400)) throw new Error("Invalid clip window");
    const source = await asset(shot.source);
    const info = probe(source);
    const sound = info.streams.some(stream => stream.codec_type === "audio");
    if (!info.streams.some(stream => stream.codec_type === "video") ||
        shot.start + shot.duration > Number(info.format.duration) + 0.04) throw new Error("Clip extends beyond available media");
    clips.push({ ...shot, source, sound });
  }
  const tracks=[];
  for (const track of edit.audio??[]) {
    const source=await asset(track.source);
    if(!probe(source).streams.some(s=>s.codec_type==="audio")||!valid(track.at??0,0,86400)||!valid(track.volume??1,0,4))throw Error("Invalid audio track");
    tracks.push({...track,source});
  }
  return { project, clips, tracks, captions: edit.captions ?? [] };
}

function timestamp(seconds) {
  return new Date(Math.round(seconds * 1000)).toISOString().slice(11, 23).replace(".", ",");
}

async function render(override, target) {
  const {project,clips,tracks,captions}=await timeline(override);
  const preview=action==="preview";
  const {width,height}=canvas720(project), fps=project.fps;
  const args = ["-hide_banner", "-loglevel", "error", "-n", "-filter_complex_threads", "1"];
  const filters = [];
  for (const [i, clip] of clips.entries()) {
    if(!valid(clip.speed??1,0.5,2)||!valid(clip.volume??1,0,4))throw Error("Invalid clip speed or gain");
    args.push("-ss", String(clip.start), "-t",String(clip.duration), "-protocol_whitelist","file,pipe","-i", clip.source);
    const fit = `scale=${width}:${height}:force_original_aspect_ratio=decrease,pad=${width}:${height}:(ow-iw)/2:(oh-ih)/2`;
    filters.push(`[${i}:v]${fit},setsar=1,fps=${fps},format=yuv420p,trim=duration=${clip.duration},setpts=(PTS-STARTPTS)/${clip.speed??1},fps=${fps}[v${i}]`);
    const audio = clip.sound ? `[${i}:a]aresample=48000,aformat=channel_layouts=stereo,apad` : "anullsrc=r=48000:cl=stereo";
    filters.push(`${audio},atrim=duration=${clip.duration},asetpts=PTS-STARTPTS,atempo=${clip.speed??1},volume=${clip.volume??1}[a${i}]`);
  }
  filters.push(clips.map((_, i) => `[v${i}][a${i}]`).join("") + `concat=n=${clips.length}:v=1:a=1[v][a]`);
  for(const [i,track] of tracks.entries()){
    args.push("-protocol_whitelist","file,pipe","-i",track.source);
    filters.push(`[${clips.length+i}:a]aresample=48000,asetpts=PTS-STARTPTS,volume=${track.volume??1},adelay=${Math.round((track.at??0)*1000)}:all=1[m${i}]`);
  }
  if(tracks.length)filters.push("[a]"+tracks.map((_,i)=>"[m"+i+"]").join("")+"amix=inputs="+(1+tracks.length)+":duration=first:normalize=0,alimiter=latency=1[mix]");
  const output = resolve(target ?? input ?? join(root, preview?"preview.mp4":"final.mp4"));
  await mkdir(dirname(output), { recursive: true });
  if (captions.length) {
    let srt = "";
    for (const [index, caption] of captions.entries()) {
      const { start, end, text } = caption;
      if (!valid(start, 0, 86400) || !valid(end, start, 86400) || typeof text !== "string") throw new Error("Invalid caption");
      srt += `${index + 1}\n${timestamp(start)} --> ${timestamp(end)}\n${text}\n\n`;
    }
    await writeFile(output + ".srt", srt, { flag: "wx" });
    args.push("-i", output + ".srt");
  }
  args.push("-filter_complex", filters.join(";"), "-map", "[v]", "-map", tracks.length?"[mix]":"[a]");
  if (captions.length) args.push("-map", (clips.length+tracks.length) + ":s", "-c:s", "mov_text");
  run("ffmpeg", [...args, "-c:v", "libx264", "-preset",preview?"ultrafast":"medium","-crf",preview?"29":"18", "-c:a", "aac", "-movflags", "+faststart", output]);
  console.log(output);
}

async function storyboard() {
  const source = await asset("assets/reference.mp4");
  const report = await analyze(source, root, probe, run);
  const segments = input ? JSON.parse((await readFile(resolve(input),"utf8")).replace(/^\uFEFF/,"")).segments : [];
  if (!Array.isArray(segments)) throw Error("Expected transcript segments");
  const captions = segments.map(({start,end,text,speaker,words}) => {
    if (!valid(start,0,report.duration) || !valid(end,start,report.duration+0.04) || start===end ||
        typeof text!=="string" || !text.trim()) throw Error("Invalid transcript time range");
    return {start,end,text,speaker,words};
  });
  const shots=report.shots.map(shot=>({...shot,dialogue:captions.filter(c=>c.start<shot.end && c.end>shot.start),
    description:"",references:[],replacement:null}));
  const clips=shots.map(({uuid,start,duration})=>({uuid,start,duration,source:"assets/reference.mp4"}));
  await write("storyboard.draft.json",{sha256:report.sha256,shots});
  await write("timeline.draft.json",{clips,captions});
  console.log(JSON.stringify({shots:shots.length,captions:captions.length}));
}

async function variants() {
  const base=await read("timeline.json");
  const edits=await read("variants.json");
  if (!Array.isArray(edits)||!edits.length||edits.length>30) throw Error("Expected 1–30 variants");
  const names=new Set();
  const prepared=[];
  for (const edit of edits) {
    if (!/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(edit.name)||names.has(edit.name.toLowerCase())) throw Error("Invalid or duplicate variant");
    names.add(edit.name.toLowerCase());
    const replacements=edit.clips??{};
    if(Object.keys(replacements).some(uuid=>!base.clips.some(clip=>clip.uuid===uuid)))throw Error("Unknown shot UUID");
    const clips=base.clips.map(clip=>({...clip,...(Object.hasOwn(replacements,clip.uuid)?replacements[clip.uuid]:{}),uuid:clip.uuid}));
    const next={clips,captions:edit.captions??base.captions,audio:edit.audio??base.audio};
    await timeline(next);
    prepared.push([edit.name,next]);
  }
  const exports=join(root,"exports");
  await mkdir(exports,{recursive:true});
  for(const [name,next] of prepared){
    const target=join(exports,name+".mp4");
    await render(next,target);
    await writeFile(target+".timeline.json",JSON.stringify(next,null,2),{flag:"wx"});
  }
}

try {
  if (action === "init" && path && input) await init();
  else if (action === "analyze" && path) console.log(JSON.stringify(await analyze(path,input,probe,run),null,2));
  else if(action==="storyboard"&&path)await storyboard();
  else if(action==="variants"&&path)await variants();
  else if(action==="review"&&path)await review(root,"preview.mp4");
  else if (action === "plan" && path) {
    await readFile(manifest);
    console.log(JSON.stringify(await timeline(), null, 2));
  } else if (["render", "export", "preview"].includes(action) && path) await render();
  else if (action === "snapshot" && path && input) {
    run("ffmpeg", ["-loglevel", "error", "-n", "-i", resolve(path), "-frames:v", "1", resolve(input)]);
  } else throw new Error("project.mjs init DIR INPUT | analyze INPUT [EVIDENCE_DIR] | storyboard DIR [TRANSCRIPT] | variants DIR | review DIR | plan DIR | render DIR [MP4] | snapshot INPUT PNG");
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
