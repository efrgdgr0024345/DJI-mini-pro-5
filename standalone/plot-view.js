'use strict';
const el = id => document.getElementById(id);
const canvas = el('map'), ctx = canvas.getContext('2d');
const tiles = new Map();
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
  return out;
}

function lengthMetres(points) {
  return points.slice(1).reduce((total,[lon,lat],i)=>{
    const [x,y]=points[i];
    return total + 111320*Math.hypot((lon-x)*Math.cos(lat*Math.PI/180),lat-y);
  },0);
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
    const transit = kind==='transit';
    ctx.beginPath();
    trace(points);
    ctx.strokeStyle='#122e32';
    ctx.lineWidth=transit?5:4;
    ctx.stroke();
    ctx.setLineDash(transit?[7,4]:[]);
    ctx.strokeStyle=transit?'#50ccff':'#ffdd67';
    ctx.lineWidth=transit?3:2;
    ctx.stroke();
    ctx.setLineDash([]);
    for (let i=1;i<points.length;i++) {
      if (transit || i%2===1) arrow(points[i-1],points[i]);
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
  marker(ordered.at(-1).points.at(-1),'#ff7859');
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
}
let frame;
function schedule() {
  if (!frame) frame=requestAnimationFrame(()=>{frame=null; draw();});
}
function select(index) {
  selected=index;
  [...el('plots').children].forEach((button,i)=>button.setAttribute('aria-pressed',String(index===i-1)));
  el('export').textContent = index<0 ? 'Export all plots · KML ↓' : 'Export plot '+plan.plots[index].number+' · KML ↓';
  const ordered=legs();
  const distance=kind=>ordered.filter(l=>l.kind===kind).reduce((d,l)=>d+lengthMetres(l.points),0);
  const survey=distance('track'), transit=distance('transit');
  el('status').textContent = visible().length+' of '+plan.plots.length+' plots  ·  '+
    Math.round(survey)+' m survey  ·  '+Math.round(transit)+' m transit  ·  '+
    (Math.round(survey)+Math.round(transit))+' m total  ·  '+plan.spacing+' m spacing';
  fit();
}
async function replan() {
  el('export').disabled=true;
  el('options').querySelector('button').disabled=true;
  el('status').className='';
  el('status').textContent='Planning routes…';
  try {
    const res = await fetch('loader.php?api=v1&action=plots',{method:'POST',
      headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
      body:JSON.stringify({...input,spacing:Number(el('spacing').value)})});
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'Sign in and try again.');
    plan=data;
    el('workspace').hidden=false;
    el('spacing').value=plan.spacing;
    el('plots').replaceChildren();
    [null,...plan.plots].forEach((p,i)=>{
      const button=document.createElement('button');
      button.textContent=p?'Plot '+p.number+'  ·  stop '+i:'All plots';
      const info=document.createElement('span');
      info.textContent=p?p.classification+' · '+p.routes.length+' segments':'Show the entire assessment';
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
    el('options').querySelector('button').disabled=false;
  }
}

function download() {
  // All coordinates and plot numbers come from the validated API. Omit free text.
  const coords = line => line.map(([x,y])=>x+','+y+',0').join(' ');
  const ring = points => '<LinearRing><coordinates>'+coords(points)+'</coordinates></LinearRing>';
  const ordered = legs();
  const track = points => '<LineString><tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode><coordinates>'+
    coords(points)+'</coordinates></LineString>';
  const path = ordered.flatMap((leg,i)=>i?leg.points.slice(1):leg.points);
  const byPlot = new Map(visible().map(p=>[p,[]]));
  ordered.forEach(({kind,points,plot},i)=>{
    const label = kind==='transit'?'Transit to plot ':'Survey plot ';
    byPlot.get(plot).push('<Placemark><name>'+(i+1)+' · '+label+plot.number+'</name><styleUrl>#'+kind+
      '</styleUrl>'+track(points)+'</Placemark>');
  });
  const folders = visible().map(p=>{
    const polygons=p.polygons.map(([outer,...holes])=>'<Polygon><outerBoundaryIs>'+ring(outer)+'</outerBoundaryIs>'+
      holes.map(h=>'<innerBoundaryIs>'+ring(h)+'</innerBoundaryIs>').join('')+'</Polygon>').join('');
    const tracks=byPlot.get(p).join('');
    return '<Folder><name>Plot '+p.number+'</name><Placemark><name>Vegetation '+p.number+'</name><styleUrl>#area</styleUrl><MultiGeometry>'+
      polygons+'</MultiGeometry></Placemark>'+tracks+'</Folder>';
  });
  const xml='<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'+
    '<name>BALMA · '+plan.spacing+' m survey preview</name><description>Ground tracks for review only. Includes transit. No flight altitude, camera commands or home legs.</description>'+
    '<Style id="transit"><LineStyle><color>ffffcc50</color><width>4</width></LineStyle></Style>'+
    '<Style id="track"><LineStyle><color>ff67ddff</color><width>3</width></LineStyle></Style>'+
    '<Style id="area"><LineStyle><color>ffc6ff83</color><width>2</width></LineStyle><PolyStyle><color>5570ab16</color></PolyStyle></Style>'+
    '<Placemark><name>Continuous route</name><visibility>0</visibility>'+track(path)+'</Placemark>'+
    folders.join('')+'</Document></kml>';
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([xml],{type:'application/vnd.google-earth.kml+xml'}));
  link.download='BALMA-'+(selected<0?'all-plots':'plot-'+visible()[0].number)+'.kml';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
el('export').onclick=download;
el('options').onsubmit=e=>{e.preventDefault();replan();};
el('fit').onclick=fit;
el('zoomIn').onclick=()=>{zoom=Math.min(21,zoom+1);draw();};
el('zoomOut').onclick=()=>{zoom=Math.max(1,zoom-1);draw();};
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,...center];canvas.setPointerCapture(e.pointerId);};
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
  sessionStorage.removeItem('balma.plan');
  replan();
} catch {
  el('status').textContent='Return to BALMA and choose Drone planner to send current plots.';
}
