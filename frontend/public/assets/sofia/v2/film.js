// Local rehearsal only. The audio clock selects sounds; video time selects pose.
// Late frames are discarded. A slow or missing player leaves the 3D view intact.
const folder = '/local-media/sofia/';
function multiply(x, matrix, bias) {
  const y = bias.slice();
  for (let i = 0, p = 0; i < x.length; i++) {
    for (let j = 0; j < y.length; j++) y[j] += x[i] * matrix[p++];
  }
  return y;
}

export async function rehearse(canvas) {
  const [config, raw] = await Promise.all([
    fetch(folder + 'mouth.json').then(r => r.json()),
    fetch(folder + 'mouth.bin').then(r => r.arrayBuffer()),
  ]);
  const { width: w, height: h, symbols, offsets, points, fps } = config;
  let pos = 0;
  const [a,b,c,d,basis,mean] = config.shapes.map(shape => {
    const n = shape.reduce((x, y) => x*y);
    const arr = new Float32Array(raw, pos, n);
    pos += n*4;
    return arr;
  });
  const layer = document.createElement('canvas'), video = document.createElement('video');
  const patch = document.createElement('canvas');
  patch.width = w; patch.height = h;
  const tile = patch.getContext('2d'), image = tile.createImageData(w,h);
  const ctx = layer.getContext('2d', {alpha:false});
  let track = [], clock = () => 0, dead = false, last = -1, samples = 0, spent = 0;
  function predict() {
    const hidden = b.slice(), time = clock();
    for (const [i, offset] of offsets.entries()) {
      const t = time + offset;
      const ph = track.find(p => t >= p.start && t < p.end);
      const id = Math.max(0,symbols.indexOf(ph?.phone?.replace(/[012]/g,'')));
      const k = (i*symbols.length+id)*hidden.length;
      for (let j = 0; j < hidden.length; j++) hidden[j] += a[k+j];
    }
    const values = multiply(multiply(hidden.map(Math.tanh),c,d),basis,mean);
    for (let i = 0; i < w*h; i++) {
      for (let j = 0; j < 3; j++) image.data[i*4+j] = values[i*3+j];
      const r = ((i%w-w/2)/(w*.47))**2 + ((Math.floor(i/w)-h/2)/(h*.48))**2;
      image.data[i*4+3] = (1-r)*720;
    }
    tile.putImageData(image,0,0);
  }
  function restore() {
    dead = true;
    layer.remove();
    canvas.parentElement?.removeAttribute('data-film');
    video.pause(); video.removeAttribute('src'); video.load();
  }
  function draw(now, meta) {
    if (dead) return;
    video.requestVideoFrameCallback(draw);
    const i = Math.round(meta.mediaTime*fps);
    if (last === i || !points[i]) return;
    last = i;
    const [x,y,size,angle] = points[i];
    const start = performance.now();
    ctx.drawImage(video, 0, 0);
    predict();
    ctx.save();
    ctx.translate(x,y); ctx.rotate(angle);
    ctx.drawImage(patch,-size/2,-size/4,size,size/2);
    ctx.restore();
    spent += performance.now()-start;
    if (++samples === 50) {
      if (spent/samples > 1000/fps || (i > 54 && meta.presentedFrames < 45)) return restore();
      samples = spent = 0;
    }
    if (!layer.isConnected && canvas.isConnected) {
      canvas.after(layer);
      canvas.parentElement.dataset.film = 'rehearsal';
    }
  }
  video.muted = true; video.loop = true; video.playsInline = true;
  video.src = folder + 'base.mp4';
  await video.play();
  layer.width = video.videoWidth; layer.height = video.videoHeight;
  layer.className = 'sofia__face sofia__film';
  layer.setAttribute('aria-label', 'AI avatar · 3D rehearsal film');
  layer.onclick = () => canvas.click();
  video.requestVideoFrameCallback(draw);
  return {
    speak(line, now) { track = line.track?.phones || []; clock = now; },
    quiet() { track = []; },
    destroy: restore,
  };
}
