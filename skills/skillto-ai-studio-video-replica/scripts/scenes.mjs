import { mkdir, writeFile, stat, readFile, rename } from "node:fs/promises";
import { createReadStream } from "node:fs";
import { join, resolve } from "node:path";
import { createHash, randomUUID } from "node:crypto";

export async function analyze(file, evidence, probe, run) {
  file = resolve(file);
  if (!(await stat(file)).isFile()) throw Error("Expected a local media file");
  const info = probe(file);
  const video = info.streams.find(s=>s.codec_type==="video" && !s.disposition?.attached_pic);
  const duration = Number(info.format.duration);
  if (!video || !(duration>0 && duration<=86400)) throw Error("Invalid video");
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  const sha256=hash.digest("hex");
  const args=["-nostdin","-hide_banner","-loglevel","error","-protocol_whitelist","file,pipe","-i",file,"-an","-vf",
    "scale=320:-2,select='eq(n,0)+gt(scene,0.30)',metadata=mode=print:file=-"];
  const folder=evidence && join(evidence,"frames-"+sha256.slice(0,16));
  const report=evidence && join(evidence,"analysis.json");
  if (evidence) {
    const cached=await readFile(report,"utf8").then(JSON.parse).catch(e=>{if(e.code!=="ENOENT")throw e});
    if(cached?.sha256===sha256 && cached.version===1 && cached.shots.length &&
      (await Promise.all(cached.shots.map(s=>stat(join(evidence,s.frame)).then(f=>f.size>0,()=>false)))).every(Boolean))return cached;
    await mkdir(folder,{recursive:true});
    args.push("-fps_mode","vfr","-q:v","3","-y",join(folder,"%06d.jpg"));
  } else args.push("-f","null","-");
  const log=run("ffmpeg",args,true);
  const cuts=Array.from(log.matchAll(/pts_time:([-+.\deE]+)/g),m=>Number(m[1]));
  if(!cuts.length)throw Error("No decoded scene evidence");
  const origin=cuts[0];
  const shots=cuts.map((time,i)=>{
    const start=Math.max(0,time-origin);
    const end=Math.min(duration,i+1<cuts.length?cuts[i+1]-origin:duration);
    return {uuid:sha256.slice(0,16)+"-"+(i+1),start,end,duration:end-start,
      ...(folder?{frame:"frames-"+sha256.slice(0,16)+"/"+String(i+1).padStart(6,"0")+".jpg"}:{})};
  }).filter(shot=>shot.duration>0);
  const result={version:1,sha256,duration,width:video.width,height:video.height,
    audio:info.streams.some(s=>s.codec_type==="audio"),shots};
  if(report){
    const tmp=report+"."+randomUUID();
    await writeFile(tmp,JSON.stringify(result,null,2),{flag:"wx"});await rename(tmp,report);
  }
  return result;
}

export async function review(root,preview) {
  // Only a project-local, fixed media URL enters the page. Comments never leave the browser.
  if(!(await stat(join(root,preview))).isFile())throw Error("Render a preview first");
  const html=`<!doctype html><html lang="zh"><meta charset="utf-8"><title>Studio · Review</title>
<style>body{background:#171820;color:#f3f4f8;margin:4vh auto;width:min(92%,1100px);font:16px system-ui}video{display:block;width:100%;max-height:65vh;background:black}input,button{padding:12px;border:0;border-radius:8px;margin:12px 4px}input{width:55%}button{cursor:pointer}li{border-top:1px solid #494953}</style>
<h2>SkillTo.ai Studio · 时间码审片</h2><video controls src="preview.mp4"></video>
<form><input required maxlength="2000" placeholder="在当前时间添加修改意见"><button>添加意见</button><button type="button" id="save">导出修改清单</button></form><ol></ol>
<script>
const notes=[],v=document.querySelector("video"),input=document.querySelector("input");
document.querySelector("form").onsubmit=e=>{e.preventDefault();v.pause();const time=Number(v.currentTime.toFixed(3));const note={time,text:input.value};notes.push(note);
const li=document.createElement("li"),btn=document.createElement("button");btn.textContent=time+" s";btn.onclick=()=>{v.currentTime=time;v.pause()};li.append(btn,document.createTextNode(note.text));document.querySelector("ol").append(li);input.value=""};
document.querySelector("#save").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(notes,null,2)],{type:"application/json"}));a.download="feedback.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)};
</script></html>`;
  await writeFile(join(root,"review.html"),html,{flag:"wx"});
}
