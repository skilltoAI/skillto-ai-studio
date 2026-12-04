export function stage(root, width, height, styleText) {
  const shadow = root.attachShadow({mode:'open'});
  const css = document.createElement('style');
  css.textContent = styleText;
  const frame = document.createElement('div');
  frame.id = 'stage';
  for (const [id,canvas] of [['world',false],['fxb',true],['fxc',true],['top',false],['fxt',true],
    ['vig',false],['grain',false],['glc',false],['trc',true],['flash',false],['ov',false],['fade',false]]) {
    const element = document.createElement(canvas ? 'canvas' : 'div');
    element.id = id;
    if (canvas) {
      element.width = width;
      element.height = height;
    }
    if (['fxb','fxc','fxt','top','trc','ov'].includes(id)) element.className = 'layer';
    frame.append(element);
  }
  shadow.append(css,frame);
  const element = id => shadow.getElementById(id);
  const world = element('world');
  const top = element('top');
  const backgrounds = ['fxb','fxc','fxt'].map(id => element(id).getContext('2d'));
  const scenes = [], queue = [];
  function scene(s,e,bg,opt) {
    const base = document.createElement('div');
    base.className = 'sc';
    base.style.background = bg;
    const overlay = document.createElement('div');
    overlay.className='layer';
    world.appendChild(base);
    top.appendChild(overlay);
    const item = {s,e,el:base,top:overlay,opt,update(){},cam(){return null;}};
    scenes.push(item);
    return item;
  }
  function seek(time) {
    for (const context of backgrounds) context.clearRect(0,0,width,height);
    let camera;
    for (const item of scenes) {
      const active = time >= item.s - .0001 && time < item.e;
      item.el.style.display = item.top.style.display = active ? 'block' : 'none';
      if (active) {
        item.update(time);
        camera = item.cam(time) || camera;
      }
    }
    world.style.transform = camera ? [
      'translate('+(camera.sx || 0)+'px,'+(camera.sy || 0)+'px)',
      'scale('+(camera.z || 1)+')',
      'rotate('+(camera.r || 0)+'deg)',
      'translate('+(width/2 - (camera.x || width/2))+'px,'+(height/2 - (camera.y || height/2))+'px)',
    ].join(' ') : '';
    for (const [draw, layer] of queue.splice(0)) {
      const context = backgrounds[layer === 'top' ? 2 : layer ? 1 : 0];
      context.save();
      draw(context,time);
      context.restore();
    }
  }
  return {element,scene,seek,draw:(fn,layer) => queue.push([fn,layer])};
}
