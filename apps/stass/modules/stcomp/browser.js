(() => {
  const {picture,width,height,fps,durationFrames} = JSON.parse(document.querySelector('#stcomp-data').textContent);
  const clock = {time:0};
  let groups = [];
  const render = time => {
    const frame = time * fps;
    for (const {item, host, layers} of groups) {
      const local = frame - item.startFrame;
      const active = local >= -0.00001 && local < item.durationFrames - 0.00001;
      host.style.visibility = active ? 'visible' : 'hidden';
      if (!active) continue;
      const start = item.sourceStartFrame || 0;
      const original = Math.max(0,local) * item.templateFps / fps + start;
      const extra = Math.max(0,start + item.durationFrames * item.templateFps / fps - item.timing.nativeFrames);
      const hold = item.timing.holdFrame ?? item.timing.nativeFrames;
      const current = original < hold ? original : Math.max(hold, original-extra);
      for (const {spec, element, seek} of layers) {
        const offset = current - spec.startFrame;
        const visible = offset >= 0 && offset < spec.durationFrames;
        element.style.visibility = visible ? 'visible' : 'hidden';
        if (visible) seek(offset/item.templateFps);
      }
    }
  };
  const duration = durationFrames / fps;
  const timeline = gsap.timeline({paused:true});
  timeline.to(clock,{time:duration,duration,ease:'none',onUpdate:() => render(clock.time)},0);
  window.__timelines ||= {};
  window.__timelines['stcomp-root'] = timeline;
  window.__hf ||= {};
  window.__hf.buildReady ||= {};
  window.__hf.buildReady.stcomp = Promise.all(picture.map(async (item,index) => {
    const host = document.getElementById('group-'+index);
    const images = Object.values(item.media).flat().flatMap(asset => asset.frames.length ? asset.frames : [asset.url]);
    await Promise.all([...new Set(images)].map(async url => {
      const image = new Image();
      image.src = url;
      await image.decode();
    }));
    const assetUrl = path => {
      if (!/^assets\/[A-Za-z0-9._/-]+$/.test(path) || path.split('/').includes('..')) throw new Error('Invalid composition asset');
      return new URL(item.directory+'/'+path,location.href).href;
    };
    const layers = await Promise.all(item.compositions.map(async spec => {
      const element = document.createElement('div');
      element.className = 'stcomp-layer';
      element.style.cssText = 'width:'+item.width+'px;height:'+item.height+'px;z-index:'+spec.zIndex+
        ';transform:scale('+width/item.width+','+height/item.height+')';
      host.appendChild(element);
      const part = await import('./'+item.directory+'/'+spec.entry);
      const {stage} = await import('./stcomp-stage.js');
      const seek = await part.mount({root:element,width:item.width,height:item.height,
        content:item.content,media:item.media,palette:item.palette,fonts:item.fonts,assetUrl,stage});
      if (typeof seek !== 'function') throw new Error('Composition mount must return a seek function: ' + spec.id);
      return {spec,element,seek};
    }));
    return {item,host,layers};
  })).then(result => {
    groups = result;
    render(clock.time);
  });
})();
