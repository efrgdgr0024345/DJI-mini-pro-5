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
    el('#overlay').src = URL.createObjectURL(image);
    await el('#overlay').decode();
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
el('#opacity').oninput = event => { el('#overlay').style.opacity = event.target.value/100; };
el('#approve').onclick = async () => {
  try { state(await api('approve',{sha256:digest})); }
  catch (err) { el('#error').textContent = err.message; }
};
