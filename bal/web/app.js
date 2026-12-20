'use strict';
const el = selector => document.querySelector(selector);
let credential, digest;
async function api(route, data) {
  const response = await fetch('/' + route + location.search, {
    method: data ? 'POST' : 'GET',
    headers: { Authorization: 'Bearer ' + credential, 'Content-Type': 'application/json' },
    body: data ? JSON.stringify(data) : undefined
  });
  if (!response.ok) throw Error((await response.json()).message);
  return route === 'image' ? response.blob() : response.json();
}
function state(job) {
  el('#status').textContent = job.state === 'review' ? 'Awaiting approval' : 'Published';
  el('#approve').hidden = job.state !== 'review';
}
el('form').onsubmit = async event => {
  event.preventDefault();
  el('#error').textContent = '';
  credential = el('#token').value;
  el('#token').value = '';
  try {
    const job = await api('job');
    if (!job.upload?.complete) throw Error('Survey still in progress. Try again after processing.');
    const image = await api('image');
    const {survey, upload} = job;
    const meta = upload.metadata;
    const [w,s,e,n] = meta.bounds;
    digest = upload.sha256;
    const bytes = await image.arrayBuffer();
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    if (Array.from(hash, b => b.toString(16).padStart(2, '0')).join('') !== digest)
      throw Error('Layer digest mismatch');
    el('#overlay').src = URL.createObjectURL(image);
    await el('#overlay').decode();
    renderSurface(bytes);
    el('.map').style.aspectRatio = ((e-w)*Math.cos((s+n)*Math.PI/360)/(n-s)).toString();
    for (const ring of survey.geometry.coordinates) {
      const path = document.createElementNS('http://www.w3.org/2000/svg','path');
      const points = ring.map(([x,y]) => [(x-w)*1000/(e-w),(n-y)*1000/(n-s)].join(','));
      path.setAttribute('d','M' + points.join(' L') + ' Z');
      el('svg').append(path);
    }
    el('#title').textContent = survey.assessment_id + ' / ' + survey.survey_id + ' · r' + survey.revision;
    for (const [label,value] of Object.entries({
      'Acquired':meta.acquired_at,'Source':meta.source,'Units':meta.units,
      'Uncertainty':meta.uncertainty,'Extent (W, S, E, N)':meta.bounds.join(', ') + ' · ' + meta.crs,
      'Ground height and slope':survey.terrain == null ? 'Unknown · terrain missing' : 'Not evaluated in this view',
      'SHA-256':digest
    })) {
      const dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = label;
      dd.textContent = value;
      el('dl').append(dt,dd);
    }
    state(job);
    el('form').hidden = true;
    el('section').hidden = false;
  } catch (err) { el('#error').textContent = err.message; }
};
el('#opacity').oninput = event => { el('#overlay').style.opacity = el('#surface').style.opacity = event.target.value/100; };
el('#approve').onclick = async () => {
  try { state(await api('approve',{sha256:digest})); }
  catch (err) { el('#error').textContent = err.message; }
};

// Read the optional DSM1 companion grid in the already verified PNG.
function renderSurface(buffer) {
  const bytes = new DataView(buffer);
  const image = el('#overlay');
  const width = image.naturalWidth, height = image.naturalHeight;
  let start;
  for (let offset = 8; offset + 12 <= bytes.byteLength;) {
    const length = bytes.getUint32(offset);
    if (bytes.getUint32(offset+4) === 0x62614c53) { // baLS
      if (length !== 4+4*width*height || bytes.getUint32(offset+8) !== 0x44534d31)
        throw Error('Invalid surface grid');
      start = offset + 12;
      break;
    }
    offset += length + 12;
  }
  if (!start) return;
  function sample(i) {
    const z = bytes.getFloat32(start + 4*i);
    return Number.isFinite(z) && z !== -9999 ? z : null;
  }
  let min = Infinity, max = -Infinity;
  for (let i=0; i<width*height; i++) {
    const z = sample(i);
    if (z === null) continue;
    min = Math.min(min,z);
    max = Math.max(max,z);
  }
  if (!Number.isFinite(min)) return;
  const canvas = el('#surface');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  const pixels = ctx.createImageData(width,height);
  const colors = [[41,51,112],[38,165,147],[255,220,106]];
  for (let i=0; i<width*height; i++) {
    const z = sample(i);
    if (z === null) continue;
    const t = 2*(z-min)/(max-min || 1);
    const k = t >= 1 ? 1 : 0;
    for (let c=0; c<3; c++)
      pixels.data[4*i+c] = colors[k][c]*(1-t+k) + colors[k+1][c]*(t-k);
    pixels.data[4*i+3] = 255;
  }
  ctx.putImageData(pixels,0,0);
  el('#scale span:first-child').textContent = min.toFixed(2);
  el('#scale span:last-child').textContent = max.toFixed(2);
  el('#products').hidden = false;
  el('#showSurface').onchange = event => {
    image.hidden = event.target.checked;
    canvas.hidden = el('#scale').hidden = !image.hidden;
  };
  const message = 'Point at the map to inspect the simulated elevation.';
  el('#reading').textContent = message;
  const map = el('.map');
  map.onpointerleave = () => { el('#reading').textContent = message; };
  map.onpointermove = event => {
    const rect = map.getBoundingClientRect();
    const col = Math.floor((event.clientX-rect.left)/rect.width*width);
    const row = Math.floor((event.clientY-rect.top)/rect.height*height);
    const z = col>=0 && col<width && row>=0 && row<height ? sample(row*width+col) : null;
    el('#reading').textContent = z === null ? 'No surface data here' : z.toFixed(2)+' m AHD · simulated';
  };
}
