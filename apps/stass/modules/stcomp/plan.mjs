import { probe } from './project.mjs';

const tagSet = values => new Set((values || []).map(value => value.toLowerCase().trim()));
const hits = (query,tags) => [...query].filter(value => tags.some(tag => tag.includes(value) || value.includes(tag))).length;
export function eligible(record, query) {
  if (record.archived) return false;
  const m = record.manifest;
  if (query.width && m.width * query.height !== m.height * query.width) return false;
  if (query.overlay !== undefined && query.overlay && !m.overlay) return false;
  if (query.seconds !== undefined && (m.timing.minFrames > query.seconds*m.fps + .001 ||
    m.timing.maxFrames < query.seconds*m.fps - .001)) return false;
  if (query.media && Object.entries(m.media).some(([key,slot]) => {
    const entries = query.media[key] || [];
    return entries.length < slot.min || entries.length > slot.max || entries.some(entry => !slot.kinds.includes(entry.kind));
  })) return false;
  if (query.content && Object.entries(query.content).some(([key,value]) => {
    const slot = record.contentSchema.properties[key];
    return !slot || (Array.isArray(value) && (value.length > slot.maxItems || value.length < (slot.minItems || 0)));
  })) return false;
  return true;
}
export function rank(records, query) {
  const semantics = tagSet(query.semantics), themes = tagSet(query.themes);
  return records.filter(record => eligible(record,query)).map(record => {
    const semanticMatches = hits(semantics,record.manifest.semantics.map(tag => tag.toLowerCase()));
    const themeMatches = hits(themes,record.manifest.themes.map(tag => tag.toLowerCase()));
    const materialCount = Object.values(query.media || {}).reduce((sum,media) => sum+media.length,0);
    const rating = record.rating ?? 0;
    return {record,semanticMatches,themeMatches,materialCount,rating};
  }).filter(item => !semantics.size || item.semanticMatches).sort((a,b) =>
    b.semanticMatches-a.semanticMatches || b.themeMatches-a.themeMatches ||
    b.rating-a.rating || b.materialCount-a.materialCount || a.record.template.id.localeCompare(b.record.template.id));
}

export async function plan({title,width,height,fps,durationFrames,voice,segments,candidates,palette,fonts,originalAudio}) {
  if (!Number.isSafeInteger(fps) || fps < 1 || !Array.isArray(segments) || !Array.isArray(candidates)) {
    throw new Error('Plan requires fps, semantic segments, and library candidates');
  }
  if (voice && !durationFrames) {
    const info = await probe(voice.file);
    const stream = info.streams.find(row => row.codec_type==='audio');
    if (!stream) throw new Error('Narration file has no audio stream');
    durationFrames = Math.ceil(Number(stream.duration || info.format.duration)*fps);
  }
  if (!Number.isSafeInteger(durationFrames) || durationFrames < 1) throw new Error('No measured narration or requested duration');
  const instances = [], decisions = [], gaps = [];
  let covered = 0;
  for (const [index, segment] of segments.entries()) {
    const {startFrame,endFrame} = segment;
    if (!Number.isSafeInteger(startFrame) || !Number.isSafeInteger(endFrame) ||
        startFrame < 0 || startFrame >= endFrame || endFrame > durationFrames) throw new Error('Bad segment interval: ' + index);
    const track = segment.track || 0;
    const suitable = candidates.filter(record => !segment.templateId || record.template.id === segment.templateId)
      .map(record => ({...record, binding:segment.bindings?.[record.template.id]})).filter(row => row.binding);
    const scored = suitable.flatMap(record => rank([record],{semantics:segment.semantics,themes:segment.themes,width,height,
      overlay:track>0,seconds:(endFrame-startFrame)/fps,media:record.binding.media,content:record.binding.content}));
    scored.sort((a,b) => b.semanticMatches-a.semanticMatches || b.themeMatches-a.themeMatches ||
      b.rating-a.rating || b.materialCount-a.materialCount || a.record.template.id.localeCompare(b.record.template.id));
    if (track===0) {
      if (startFrame < covered) throw new Error('Main track segments must be ordered and independent');
      if (startFrame > covered) gaps.push({startFrame:covered,endFrame:startFrame,reason:'Missing storyboard interval'});
      covered = endFrame;
    }
    if (!scored.length) {
      gaps.push({startFrame,endFrame,semantics:segment.semantics,reason:'No compatible version and bindings'});
      continue;
    }
    const {record,semanticMatches,themeMatches,materialCount} = scored[0];
    const binding = record.binding;
    instances.push({id:'clip-'+(index+1),template:record.template,startFrame,durationFrames:endFrame-startFrame,
      track,zIndex:segment.zIndex ?? track,content:binding.content,media:binding.media || {},
      palette:binding.palette,fonts:binding.fonts});
    decisions.push({segment:index,template:record.template,rating:record.rating ?? null,semanticMatches,themeMatches,
      materialCount,alternatives:scored.slice(1).map(row=>({template:row.record.template,rating:row.record.rating ?? null})),
      excluded:suitable.filter(row=>!scored.some(item=>item.record.template.digest===row.template.digest))
        .map(row=>({template:row.template,reason:'Semantic, timing, format or binding mismatch'}))});
  }
  if (covered < durationFrames) gaps.push({startFrame:covered,endFrame:durationFrames,reason:'Uncovered narration tail'});
  return {timeline:{contractVersion:1,title,width,height,fps,durationFrames,instances,
    voice:voice && {...voice,startFrame:0,durationFrames},palette,fonts,originalAudio},decisions,gaps,ready:!gaps.length&&instances.length>0};
}
