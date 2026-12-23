'use strict';
const el = id => document.getElementById(id);
const canvas = el('map'), ctx = canvas.getContext('2d');
const tiles = new Map();
let picking=false, busy=false, ready=false;
let input, plan, selected = -1, zoom, center, drag;
const visible = () => selected < 0 ? plan.plots : [plan.plots[selected]];
const world = ([lon,lat]) => [(lon+180)/360, (1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2];
const scale = () => 256 * 2**zoom;

// A single-plot export starts at that plot, without the preceding plot's exit.
function legs() {
  const out = [];
  for (const p of visible()) {
    p.routes.forEach((points,i)=>{
      if (out.length) out.push({plot:p,kind:'transit',points:p.transits[i]});
      out.push({plot:p,kind:'track',points});
    });
  }
  if (plan.launch) {
    const first=out[0].plot, last=out.at(-1).plot;
    out.unshift({plot:first,kind:'home',points:first.outbound});
    out.push({plot:last,kind:'home',points:last.inbound});
  }
  return out;
}

function lengthMetres(points) {
  return points.slice(1).reduce((total,[lon,lat],i)=>{
    const [x,y]=points[i];
    return total + 111320*Math.hypot((lon-x)*Math.cos(lat*Math.PI/180),lat-y);
  },0);
}

// The planner stores survey sweeps in pairs. Odd-to-even connectors are
// turns, not photo runs. Centre the nominal 2 s cadence on each sweep.
const photoStep = 4 * 2; // metres at the review KMZ's 4 m/s waypoint speed
function photoPoints(routes) {
  const photos = [];
  for (const line of routes) {
    for (let i=1; i<line.length; i+=2) {
      const a=line[i-1], b=line[i];
      const length=lengthMetres([a,b]);
      if (!length) continue;
      const count=Math.ceil(length/photoStep);
      const first=(length-(count-1)*photoStep)/2;
      for (let j=0;j<count;j++) {
        const t=(first+j*photoStep)/length;
        photos.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);
      }
    }
  }
  return photos;
}

function fit() {
  if (!plan) return;
  const points = visible().flatMap(p => p.polygons.flatMap(poly => poly[0].map(world)));
  for (const leg of legs()) for (const point of leg.points) points.push(world(point));
  const xs = points.map(p=>p[0]), ys = points.map(p=>p[1]);
  const x = xs.reduce((a,b)=>Math.min(a,b)), y = ys.reduce((a,b)=>Math.min(a,b));
  const w = xs.reduce((a,b)=>Math.max(a,b))-x, h = ys.reduce((a,b)=>Math.max(a,b))-y;
  center = [x+w/2,y+h/2];
  zoom = Math.max(1,Math.min(21,Math.log2(Math.min((canvas.clientWidth-80)/w,(canvas.clientHeight-148)/h)/256)));
  draw();
}

function draw() {
  if (!plan || !center) return;
  const width = canvas.clientWidth, height = canvas.clientHeight, ratio = Math.min(devicePixelRatio,2);
  canvas.width = width*ratio;
  canvas.height = height*ratio;
  ctx.scale(ratio,ratio);
  const size = scale(), left = center[0]*size-width/2, top = center[1]*size-height/2;
  const pixel = coord => {
    const [x,y] = world(coord);
    return [x*size-left,y*size-top];
  };
  const z = Math.min(19, Math.floor(zoom)), tile = size/2**z;
  let unavailable = false;
  for (let x=Math.floor(left/tile); x<Math.ceil((left+width)/tile); x++) {
    for (let y=Math.floor(top/tile); y<Math.ceil((top+height)/tile); y++) {
      if (x<0 || y<0 || x>=2**z || y>=2**z) continue;
      const url = plan.basemap.replace('{z}',z).replace('{x}',x).replace('{y}',y);
      let image = tiles.get(url);
      if (!image) {
        image = new Image();
        image.referrerPolicy = 'no-referrer';
        image.onload = image.onerror = schedule;
        tiles.set(url,image);
        image.src = url;
      }
      if (image.naturalWidth) ctx.drawImage(image,x*tile-left,y*tile-top,tile+.5,tile+.5);
      else if (image.complete) unavailable = true;
    }
  }
  if (tiles.size>300) {
    for (const [key,img] of tiles) {
      if (tiles.size<=200) break;
      if (img.complete) tiles.delete(key);
    }
  }
  el('tiles').textContent = unavailable ? 'Some imagery tiles are unavailable. The outlines and routes still use the imported coordinates.' : '';
  ctx.fillStyle = 'rgba(10,30,32,.28)';
  ctx.fillRect(0,0,width,height);
  ctx.lineJoin = ctx.lineCap = 'round';
  function trace(points) {
    ctx.moveTo(...pixel(points[0]));
    for (const point of points.slice(1)) ctx.lineTo(...pixel(point));
  }
  for (const plot of visible()) {
    for (const poly of plot.polygons) {
      ctx.beginPath();
      poly.forEach(trace);
      ctx.strokeStyle='#83ffc6';
      ctx.fillStyle='rgba(22,171,112,.32)';
      ctx.lineWidth=2;
      ctx.fill('evenodd');
      ctx.stroke();
    }
  }
  const ordered = legs();
  function arrow(a,b) {
    const [x,y]=pixel(a), [u,v]=pixel(b);
    if (Math.hypot(u-x,v-y)<32) return;
    ctx.save();
    ctx.translate((x+u)/2,(y+v)/2);
    ctx.rotate(Math.atan2(v-y,u-x));
    ctx.beginPath();
    ctx.moveTo(-4,-4);
    ctx.lineTo(3,0);
    ctx.lineTo(-4,4);
    ctx.strokeStyle='#123c3c';
    ctx.lineWidth=4;
    ctx.stroke();
    ctx.strokeStyle='#fff';
    ctx.lineWidth=2;
    ctx.stroke();
    ctx.restore();
  }
  for (const {kind,points} of ordered) {
    const transit = kind!=='track';
    ctx.beginPath();
    trace(points);
    ctx.strokeStyle='#122e32';
    ctx.lineWidth=transit?5:4;
    ctx.stroke();

    ctx.strokeStyle=transit?'#339bff':'#ffdd67';
    ctx.lineWidth=transit?3:2;
    ctx.stroke();

    for (let i=1;i<points.length;i++) {
      if (transit || (!el('showPhotos').checked && i%2===1)) arrow(points[i-1],points[i]);
    }
  }
  function marker(point,colour) {
    ctx.beginPath();
    ctx.arc(...pixel(point),5,0,2*Math.PI);
    ctx.fillStyle=colour;
    ctx.fill();
    ctx.strokeStyle='#123c3c';
    ctx.lineWidth=2;
    ctx.stroke();
  }
  marker(ordered[0].points[0],'white');
  marker(ordered.at(plan.launch?-2:-1).points.at(-1),'#ff7859');
  if (plan.launch) {
    const [x,y]=pixel(plan.launch);
    ctx.fillStyle='#ffb34c';
    ctx.fillRect(x-11,y-11,22,22);
    ctx.fillStyle='#123c3c';
    ctx.font='bold 14px system-ui';
    ctx.fillText('H',x-5,y+5);
  }
  for (const plot of visible()) {
    for (const poly of plot.polygons) {
      const points = poly[0].map(pixel);
      const [x,y] = points.reduce((best,p) => p[1]<best[1]?p:best);
      const label = 'P'+plot.number;
      ctx.font='bold 13px system-ui';
      ctx.fillStyle='#123c3c';
      ctx.fillRect(x-6,y-27,ctx.measureText(label).width+12,21);
      ctx.fillStyle='white';
      ctx.fillText(label,x,y-12);
    }
  }
  if (el('showPhotos').checked) {
    const stepPixels=photoStep*size/(40075200*Math.cos(visible()[0].routes[0][0][1]*Math.PI/180));
    const r=Math.max(1.3,Math.min(4,stepPixels*.23));
    ctx.fillStyle='#0064ee';
    ctx.strokeStyle='white';
    ctx.lineWidth=Math.min(1.4,r*.4);
    for (const plot of visible()) {
      for (const point of plot.photos) {
        const [x,y]=pixel(point);
        if (x<-5 || y<-5 || x>width+5 || y>height+5) continue;
        ctx.beginPath();
        ctx.arc(x,y,r,0,2*Math.PI);
        ctx.fill();
        ctx.stroke();
      }
    }
  }
}
let frame;
function schedule() {
  if (!frame) frame=requestAnimationFrame(()=>{frame=null; draw();});
}
function select(index) {
  if (selected!==index) el('highest').value='';
  selected=index;
  [...el('plots').children].forEach((button,i)=>button.setAttribute('aria-pressed',String(index===i-1)));
  el('export').textContent = index<0 ? 'Export all plots · KML ↓' : 'Export plot '+plan.plots[index].number+' · KML ↓';
  const ordered=legs();
  const distance=kind=>ordered.filter(l=>l.kind===kind).reduce((d,l)=>d+lengthMetres(l.points),0);
  el('photoCount').textContent=visible().reduce((n,p)=>n+p.photos.length,0).toLocaleString('en-US');
  const survey=distance('track'), transit=distance('transit')+distance('home');
  el('status').textContent = visible().length+' of '+plan.plots.length+' plots  ·  '+
    Math.round(survey)+' m survey  ·  '+Math.round(transit)+' m transit  ·  '+
    (Math.round(survey)+Math.round(transit))+' m total  ·  '+plan.spacing+' m spacing';
  fit();
  updateMission();
}
async function replan() {
  if (busy) return;
  busy=true;
  ready=false;
  updateMission();
  el('options').querySelector('button').disabled=true;
  el('spacing').disabled=true;
  el('status').className='';
  el('status').textContent='Planning routes…';
  try {
    const res = await fetch('loader.php?api=v1&action=plots',{method:'POST',
      headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
      body:JSON.stringify({...input,spacing:Number(el('spacing').value)})});
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'Sign in and try again.');
    plan=data;
    for (const p of plan.plots) p.photos=photoPoints(p.routes);
    el('launch').textContent=plan.launch?'Move launch':'Set launch on map';
    el('highest').value='';
    ready=true;
    el('flight').hidden=false;
    el('workspace').hidden=false;
    el('spacing').value=plan.spacing;
    el('plots').replaceChildren();
    [null,...plan.plots].forEach((p,i)=>{
      const button=document.createElement('button');
      button.textContent=p?'Plot '+p.number+'  ·  stop '+i:'All plots';
      const info=document.createElement('span');
      info.textContent=p?p.classification+' · '+p.photos.length+' photos':'Show the entire assessment';
      button.append(info);
      button.onclick=()=>select(i-1);
      el('plots').append(button);
    });
    select(selected);
    el('export').disabled=false;
  } catch (error) {
    el('status').className='error';
    el('status').textContent=error.message+' Check your plots and retry.';
  } finally {
    busy=false;
    updateMission();
    el('options').querySelector('button').disabled=false;
    el('spacing').disabled=false;
  }
}

function updateMission() {
  const height=el('height'), high=el('highest');
  const validHeight=height.validity.valid;
  const changed=plan && Number(el('spacing').value)!==plan.spacing;
  el('launch').disabled=busy;
  el('export').disabled=busy || !ready || !validHeight || changed || picking;
  let message='';
  if (picking) message='Click the takeoff location on the map. The orange lines show the approach and return.';
  else if (!ready || changed) message='Replan before exporting.';
  else if (!plan.launch) message='Set launch for a DJI review file. Use your actual planned takeoff point.';
  else if (!validHeight) message='Choose a height between 10 and 120 m.';
  else if (!high.validity.valid) message='Enter the highest terrain, treetop or structure over the entire route relative to takeoff. Do not guess.';
  else if (height.valueAsNumber-high.valueAsNumber<10) message='Height must exceed the entered high point by at least 10 m. Check local height limits.';
  el('mission').disabled=busy || !!message;
  const review=ready && plan.launch ? 'Launch '+plan.launch[1].toFixed(6)+', '+plan.launch[0].toFixed(6)+' · ' : '';
  el('missionStatus').textContent=review+(message || ('Entered margin: '+(height.valueAsNumber-high.valueAsNumber).toFixed(1)+' m · Straight legs at 4 m/s · Downward gimbal · No terrain or clearance verification.'));
}
for (const id of ['height','highest','spacing']) el(id).oninput=updateMission;
function setPicking(value) {
  picking=value;
  el('launch').setAttribute('aria-pressed',String(value));
  el('launch').textContent=value?'Cancel placement':plan?.launch?'Move launch':'Set launch on map';
  canvas.classList.toggle('picking',value);
  updateMission();
}
el('launch').onclick=()=>setPicking(!picking);
canvas.onclick=e=>{
  if (!picking || busy) return;
  const box=canvas.getBoundingClientRect();
  const x=center[0]+(e.clientX-box.left-box.width/2)/scale();
  const y=center[1]+(e.clientY-box.top-box.height/2)/scale();
  input.launch=[x*360-180,Math.atan(Math.sinh(Math.PI*(1-2*y)))*180/Math.PI];
  el('highest').value='';
  setPicking(false);
  replan();
};
function saveBlob(blob,name) {
  const link=document.createElement('a');
  link.href=URL.createObjectURL(blob);
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
el('mission').onclick=async ()=>{
  if (busy || el('mission').disabled) return;
  const ordered=legs();
  const minimum=ordered.reduce((sum,leg)=>sum+lengthMetres(leg.points),0)/240;
  const count=ordered.reduce((n,leg)=>n+leg.points.length-1,0);
  if (!confirm('Review export only · '+count+' planned waypoints · at least '+minimum.toFixed(1)+' min at 4 m/s before stops and climb. Verify aircraft limits and battery. Check the launch pin and all elevations. No automatic photos. Continue?')) return;
  busy=true;
  updateMission();
  try {
    const res=await fetch('loader.php?api=v1&action=mission',{method:'POST',
      headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
      body:JSON.stringify({...input,spacing:plan.spacing,selection:selected,
        height:el('height').valueAsNumber,highest:el('highest').valueAsNumber})});
    if (!res.ok) throw new Error((await res.json()).message);
    if (!res.headers.get('Content-Type')?.includes('application/vnd.google-earth.kmz')) throw new Error('Sign in and resend the plots.');
    saveBlob(await res.blob(),'Survey-Desk-review.kmz');
  } catch (error) {
    el('status').className='error';
    el('status').textContent=error.message;
  } finally {
    busy=false;
    updateMission();
  }
};

function download() {
  // All coordinates and plot numbers come from the validated API. Omit free text.
  const height=el('height').valueAsNumber;
  const coords = (line,z=0) => line.map(([x,y])=>x+','+y+','+z).join(' ');
  const ring = points => '<LinearRing><coordinates>'+coords(points)+'</coordinates></LinearRing>';
  const ordered = legs();
  const track = points => '<LineString><altitudeMode>relativeToGround</altitudeMode><coordinates>'+
    coords(points,height)+'</coordinates></LineString>';
  const path = ordered.flatMap((leg,i)=>i?leg.points.slice(1):leg.points);
  const byPlot = new Map(visible().map(p=>[p,[]]));
  ordered.forEach(({kind,points,plot},i)=>{
    const label = kind==='home'?(i===0?'Launch to plot ':'Return from plot '):kind==='transit'?'Transit to plot ':'Survey plot ';
    byPlot.get(plot).push('<Placemark><name>'+(i+1)+' · '+label+plot.number+'</name><styleUrl>#'+kind+
      '</styleUrl>'+track(points)+'</Placemark>');
  });
  const folders = visible().map(p=>{
    const polygons=p.polygons.map(([outer,...holes])=>'<Polygon><outerBoundaryIs>'+ring(outer)+'</outerBoundaryIs>'+
      holes.map(h=>'<innerBoundaryIs>'+ring(h)+'</innerBoundaryIs>').join('')+'</Polygon>').join('');
    const photos=el('showPhotos').checked ? '<Placemark><name>Planned photos · plot '+p.number+
      '</name><styleUrl>#photo</styleUrl><MultiGeometry>'+p.photos.map(point=>
        '<Point><altitudeMode>relativeToGround</altitudeMode><coordinates>'+coords([point],height)+
        '</coordinates></Point>').join('')+'</MultiGeometry></Placemark>' : '';
    const tracks=byPlot.get(p).join('')+photos;
    return '<Folder><name>Plot '+p.number+'</name><Placemark><name>Vegetation '+p.number+'</name><styleUrl>#area</styleUrl><MultiGeometry>'+
      polygons+'</MultiGeometry></Placemark>'+tracks+'</Folder>';
  });
  const xml='<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'+
    '<name>BALMA · '+plan.spacing+' m survey preview</name><description>Illustrative height above terrain. KMZ uses takeoff-relative height. No camera triggers.</description>'+
    '<Style id="photo"><IconStyle><color>ffee6400</color><scale>0.4</scale></IconStyle><LabelStyle><scale>0</scale></LabelStyle></Style>'+
    '<Style id="home"><LineStyle><color>ffff9b33</color><width>4</width></LineStyle></Style>'+
    '<Style id="transit"><LineStyle><color>ffff9b33</color><width>4</width></LineStyle></Style>'+
    '<Style id="track"><LineStyle><color>ff67ddff</color><width>3</width></LineStyle></Style>'+
    '<Style id="area"><LineStyle><color>ffc6ff83</color><width>2</width></LineStyle><PolyStyle><color>5570ab16</color></PolyStyle></Style>'+
    '<Placemark><name>Continuous route</name><visibility>0</visibility>'+track(path)+'</Placemark>'+
    folders.join('')+'</Document></kml>';
  saveBlob(new Blob([xml],{type:'application/vnd.google-earth.kml+xml'}),
    'BALMA-'+(selected<0?'all-plots':'plot-'+visible()[0].number)+'.kml');
}
el('showPhotos').onchange=draw;
el('export').onclick=download;
el('options').onsubmit=e=>{e.preventDefault();replan();};
el('fit').onclick=fit;
el('zoomIn').onclick=()=>{zoom=Math.min(21,zoom+1);draw();};
el('zoomOut').onclick=()=>{zoom=Math.max(1,zoom-1);draw();};
canvas.onpointerdown=e=>{if (picking) return; drag=[e.clientX,e.clientY,...center];canvas.setPointerCapture(e.pointerId);};
canvas.onpointermove=e=>{
  if (!drag) return;
  center=[drag[2]+(drag[0]-e.clientX)/scale(),drag[3]+(drag[1]-e.clientY)/scale()];
  schedule();
};
canvas.onlostpointercapture=()=>{drag=null;};
new ResizeObserver(fit).observe(canvas);
try {
  const saved=JSON.parse(sessionStorage.getItem('balma.plan'));
  if (!saved || Date.now()-saved.time>1800000) throw new Error();
  input=JSON.parse(saved.data);
  delete input.launch;
  sessionStorage.removeItem('balma.plan');
  replan();
} catch {
  el('status').textContent='Return to BALMA and choose Drone planner to send current plots.';
}
