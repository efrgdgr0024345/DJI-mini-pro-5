<?php
declare(strict_types=1);
if (!defined('STANDALONE_AUTHORIZED') || STANDALONE_AUTHORIZED !== true) {
    http_response_code(404);
    exit;
}
$example = json_decode(file_get_contents(__DIR__.'/../contracts/survey.json'), true, 64, JSON_THROW_ON_ERROR);
?>
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Survey planner</title>
<?= $iconLinks ?>
<style nonce="<?= htmlspecialchars($nonce, ENT_QUOTES) ?>">
:root { font: 15px/1.45 system-ui, sans-serif; color:#123c3c; background:#f2f5f0; --line:#d7e2da; --pine:#006455; --muted:#506765 }
* { box-sizing:border-box }
[hidden] { display:none !important }
body,h1,h2,p { margin:0 }
button,input,a { color:inherit; font:inherit }
button,a { font-weight:620; cursor:pointer }
button { font-size:14px; background:white; border:1px solid #b8cec5; padding:10px 14px; border-radius:9px }
button:hover { background:#eef5eb }
button:disabled { opacity:.55; cursor:default }
button.main { background:var(--pine); color:white; border-color:transparent }
button.main:hover { background:#123c3c }
:focus-visible { outline:3px solid #e2834b; outline-offset:2px }
header { background:#123c3c; color:white }
.wrap { max-width:1250px; margin:auto; padding:0 32px }
.row { display:flex; justify-content:space-between; gap:12px; align-items:center; flex-wrap:wrap }
header .row { min-height:66px; padding-block:12px }
header b { display:flex; align-items:center; gap:9px; letter-spacing:-.04em; font-size:20px }
header a { text-decoration:none; color:#c3ef9f; font-size:14px }
.title { margin:28px 0 20px }
h1 { font-size:clamp(25px,3vw,36px); line-height:1.25; letter-spacing:-.04em; overflow-wrap:anywhere }
h2 { font-size:19px; letter-spacing:-.03em }
small { color:var(--muted); font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.12em }
p,.sub { color:var(--muted); font-size:14px }
p { margin-top:6px }
.columns { display:grid; grid-template-columns:minmax(320px, .95fr) minmax(0, 2fr); gap:20px; align-items:start }
.card { padding:22px; border-radius:16px; border:1px solid var(--line); background:white; min-width:0 }
.grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px }
label { display:block; font-size:13px; font-weight:600 }
input { accent-color:var(--pine) }
input:not([type=checkbox]) { display:block; width:100%; min-width:0; padding:10px; margin-top:5px; border-radius:8px; border:1px solid #b8cbc5; background:#fbfdfb; font-size:15px; font-weight:500 }
#nameLabel { margin:16px 0 }
.wide { margin-top:16px; display:block; width:100% }
.rules { border-top:1px solid var(--line); padding-top:14px; margin-top:16px }
#mapCard { padding:0; overflow:hidden }
.mapHeader,.legend { padding:15px 20px }
#map { display:block; width:100%; background-color:#e5ede3; background-image:linear-gradient(#d7e2d9 1px,transparent 1px),linear-gradient(90deg,#d7e2d9 1px,transparent 1px); background-size:28px 28px }
#map circle.handle { cursor:grab; touch-action:none }
.legend { font-size:12px; font-weight:600 }
.legend span { display:flex; align-items:center; gap:6px }
.legend span::before { display:inline-block; content:""; width:10px; height:10px; border-radius:3px; background:#5e9563 }
.legend span:nth-child(2)::before { background:#d8773b }
.legend span:nth-child(3)::before { background:#115b91 }
.legend span:nth-child(4)::before { background:#c53832 }
#stats { display:grid; grid-template-columns:repeat(4,1fr); border-top:1px solid var(--line); padding:15px 20px; gap:10px }
#stats.hint { display:block }
#identity { overflow-wrap:anywhere }
#stats b { font-size:23px; letter-spacing:-.04em; display:block }
#status:not(:empty) { padding:12px 16px; margin-bottom:18px; background:#dcefd3; border-radius:9px; font-size:14px }
#status.error { background:#ffebde; color:#80340d }
#saved, #files { margin:20px 0 }
.entry { padding:13px 0; border-bottom:1px solid var(--line); color:var(--muted); font-size:14px }
.entry:last-child { border-bottom:none; padding-bottom:0 }
.entry strong { display:block; color:#123c3c; font-size:15px; overflow-wrap:anywhere }
.entry a { color:var(--pine) }
#phase { display:inline-block; padding:4px 11px; border-radius:20px; background:#dff5d3; color:#17543d; font-weight:600; font-size:13px }
#review label { margin-top:16px }
#meta, #savedList { overflow-wrap:anywhere }
#meta { white-space:pre-line }
#savedList { max-height:370px; overflow:auto }
#savedList .entry > div { min-width:0; max-width:100% }
#footnote { font-size:13px; margin:20px 0 40px }
@media(max-width:820px) {
 .wrap { padding:0 16px }
 .columns { grid-template-columns:1fr }
 .card { padding:16px }
 .legend,.mapHeader,#stats { padding:12px }
 #stats { grid-template-columns:repeat(2,1fr) }
 #mapCard { grid-row:1 }
 .title { margin:20px 0 14px }
 .row { gap:8px }
 #nameLabel { margin:12px 0 }
 .grid { gap:10px }
}
</style>
</head>
<body>
<header><div class="wrap row"><b><img width="36" height="36" alt="" src="loader.php?icon=mark">Survey planner</b><a href="loader.php">← Back to loader</a></div></header>
<main class="wrap">
  <div class="title row">
    <div><small>Simulation workspace</small><h1 id="title">New survey</h1></div>
    <div class="row"><a href="#saved">Saved surveys</a><button id="new" hidden>New survey</button></div>
  </div>
  <div id="status" role="status"></div>
  <div class="columns">
    <section class="card">
      <form id="planner">
        <h2>Capture settings</h2>
        <label id="nameLabel">Survey name<input id="name" required maxlength="60" value="South paddock"></label>
        <div class="grid">
          <label>Altitude (m)<input id="altitude" type="number" min="10" max="120" required value="60"></label>
          <label>Interval (s)<input id="interval" type="number" min="1" max="30" required value="2"></label>
          <label>Front overlap (%)<input id="front" type="number" min="0" max="95" required value="80"></label>
          <label>Side overlap (%)<input id="side" type="number" min="0" max="95" required value="70"></label>
          <label>Battery (min)<input id="battery" type="number" min="2" max="60" required value="30"></label>
          <label>Photos per part<input id="limit" type="number" min="1" max="1000" required value="500"></label>
        </div>
        <p class="rules">Altitude is relative to takeoff. Planning reserves 25% of the battery estimate.</p>
        <label id="revisionLabel" class="rules" hidden>
          <input id="revise" type="checkbox"> <span id="revisionText"></span>
        </label>
        <button class="main wide" id="generate">Generate and save plan</button>
      </form>
      <div id="review" hidden>
        <span id="phase"></span>
        <h2 class="rules">Survey details</h2>
        <p id="identity"></p>
        <p id="settings"></p>
        <div class="rules">
          <h2 id="nextTitle"></h2>
          <p id="nextText"></p>
          <p id="meta"></p>
          <button id="simulate" class="wide main">Create simulated layer</button>
          <label id="approvalLabel"><input id="consent" type="checkbox"> I reviewed the layer and approve this revision for local publication.</label>
          <button id="approve" class="wide main" disabled>Approve layer</button>
        </div>
        <button id="copy" class="wide">Edit a copy</button>
      </div>
      <p class="rules">Synthetic data only. Terrain clearance, ground height and slope are unknown. Never fly these KMZ files.</p>
    </section>
    <section class="card" id="mapCard">
      <div class="row mapHeader">
        <h2 id="mapTitle">Survey area</h2>
        <div class="row" id="edit">
          <label><input type="checkbox" id="exclude" checked> Exclusion</label>
          <button id="reset">Reset shape</button>
        </div>
        <div class="row" id="layers" hidden>
          <label><input type="checkbox" id="footprints" checked> Footprints</label>
          <button id="toggle" hidden>Show passes</button>
        </div>
      </div>
      <svg id="map" viewBox="0 0 600 365" aria-label="Synthetic survey boundary, exclusions and planned passes"></svg>
      <div class="row legend">
        <span>Boundary</span><span>Exclusion</span><span>Passes</span><span>Gaps</span>
      </div>
      <div id="stats"></div>
    </section>
  </div>
  <section class="card" id="files" hidden><h2>Mission parts</h2><p id="audit"></p><div id="parts"></div></section>
  <section class="card" id="saved">
    <div class="row"><h2>Saved surveys</h2><button id="reload">Refresh</button></div>
    <div id="savedList"></div>
  </section>
  <p id="footnote">Local simulation · EPSG:4326 · No controller connection or live flight commands</p>
</main>
<script nonce="<?= htmlspecialchars($nonce, ENT_QUOTES) ?>">
"use strict";
const csrf = <?= json_encode($csrf, JSON_HEX_TAG | JSON_THROW_ON_ERROR) ?>;
const example = <?= json_encode($example, JSON_HEX_TAG | JSON_THROW_ON_ERROR) ?>;
const el = id => document.getElementById(id);
const set = (id, value) => { el(id).textContent = value; };
const show = (id, yes) => el(id).toggleAttribute("hidden", !yes);
const node = (tag, value, cls) => {
  const item = document.createElement(tag);
  if (value !== undefined) item.textContent = value;
  if (cls) item.className = cls;
  return item;
};
const clone = obj => JSON.parse(JSON.stringify(obj));
const endpoint = (action, args={}) => "loader.php?" + new URLSearchParams({api:"v1",action,...args});
let project = null, geometry = clone(example.geometry), layer = false, drag = null, busy = false;

async function api(action, args={}, body) {
  const response = await fetch(endpoint(action,args), body === undefined ? {cache:"no-store"} : {
    method:"POST", headers:{"X-CSRF-Token":csrf, "Content-Type":"application/json"}, body:JSON.stringify(body)
  });
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("Session unavailable. Return to the loader and sign in.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || data.code || "Request failed");
  return data;
}

async function run(callback) {
  if (busy) return;
  busy = true;
  el("status").classList.remove("error");
  set("status","Working…");
  document.querySelectorAll("main section").forEach(section => section.inert = true);
  try {
    set("status",await callback() || "");
  } catch (err) {
    set("status",err.message);
    el("status").classList.add("error");
    el("status").scrollIntoView({block:"center"});
  } finally {
    busy = false;
    document.querySelectorAll("main section").forEach(section => section.inert = false);
  }
}

function bounds() {
  const ring = geometry.coordinates[0];
  const x = ring.map(p=>p[0]), y = ring.map(p=>p[1]);
  return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)];
}
function projection() {
  const [w,s,e,n] = bounds();
  const cos = Math.cos((n+s)*Math.PI/360);
  const k = Math.min(460/((e-w)*cos), 270/(n-s));
  return {
    xy: ([x,y]) => [300+(x-(w+e)/2)*k*cos, 182-(y-(n+s)/2)*k],
    ll: (x,y) => [+( (x-300)/(k*cos)+(w+e)/2 ).toFixed(7), +( (182-y)/k+(n+s)/2 ).toFixed(7)]
  };
}

function graphic(tag, attrs) {
  const shape = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key,value] of Object.entries(attrs)) shape.setAttribute(key,value);
  el("map").append(shape);
  return shape;
}
function draw() {
  const map = el("map");
  map.replaceChildren();
  const transform = drag?.transform || projection();
  const xy = transform.xy;
  const path = ring => "M"+ring.map(p=>xy(p).join(",")).join("L");
  const rings = geometry.coordinates;
  set("mapTitle", layer ? "Layer preview" : project ? "Planned passes" : "Survey area");
  show("toggle", !!project?.result);
  set("toggle", layer ? "Show passes" : "Show layer");
  el("footprints").disabled = layer;
  if (layer) {
    const [w,s,e,n] = project.result.metadata.bounds;
    const [x,y] = xy([w,n]), [right,bottom] = xy([e,s]);
    const id = project.id;
    const img = graphic("image", {id:"overlay",x,y,width:right-x,height:bottom-y,
      preserveAspectRatio:"none",href:endpoint("image",{id})});
    el("consent").disabled = true;
    img.onload = () => {
      if (project?.id===id && layer) el("consent").disabled = false;
    };
    img.onerror = () => {
      if (project?.id===id && layer) set("status","Image unavailable. Reload this survey before approval.");
    };
  }
  rings.forEach((ring,i) => {
    graphic("path",{d:path(ring)+"Z", stroke:i?"#bb5a21":"#236247",
      fill:i?"#ffd6ad":layer?"none":"#c2dfb7","stroke-width":2});
  });
  if (!project) {
    rings.forEach((ring,i) => ring.slice(0,-1).forEach((point,j) => {
      const [cx,cy] = xy(point);
      const handle = graphic("circle",{cx,cy,r:6,fill:"white",stroke:i?"#bb5a21":"#236247",
        class:"handle","stroke-width":2});
      handle.onpointerdown = event => {
        if (drag || busy) return;
        event.preventDefault();
        map.setPointerCapture(event.pointerId);
        drag = {i,j,transform,id:event.pointerId};
      };
    }));
  } else if (!layer) {
    for (const {geometry:g,properties:p} of project.plan.preview.features) {
      if (g.type==="Point") {
        const [cx,cy] = xy(g.coordinates);
        graphic("circle",{cx,cy,r:2.5,fill:p.kind==="gap"?"#c53832":"#115b91"});
      } else if (p.kind==="footprint" && el("footprints").checked) {
        graphic("path",{d:path(g.coordinates[0]),fill:"none",stroke:"#18556e","stroke-opacity":.12,"stroke-width":.6});
      } else if (p.kind==="track") {
        graphic("path",{d:path(g.coordinates),fill:"none",stroke:"#115b91","stroke-width":1.6});
      }
    }
  }
  if (!project) {
    el("stats").replaceChildren(node("p","Drag the white points to reshape the synthetic boundary or exclusion."));
    el("stats").classList.add("hint");
  } else {
    const summary = {"Photos":0,"Parts":project.plan.parts.length,"Minutes":0,"Gaps":project.plan.coverage.missed};
    for (const p of project.plan.parts) {
      summary.Photos += p.waypoint_count;
      summary.Minutes += p.estimated_seconds;
    }
    summary.Minutes = Math.ceil(summary.Minutes/60);
    el("stats").classList.remove("hint");
    el("stats").replaceChildren(...Object.entries(summary).map(([key,value]) => {
      const tile = node("div");
      tile.append(node("small",key),node("b",value));
      return tile;
    }));
  }
}
el("map").onpointermove = event => {
  if (!drag || drag.id!==event.pointerId) return;
  const p = new DOMPoint(event.clientX,event.clientY).matrixTransform(el("map").getScreenCTM().inverse());
  if (p.x<12 || p.x>588 || p.y<12 || p.y>353) return;
  const ring = geometry.coordinates[drag.i];
  ring[drag.j] = drag.transform.ll(p.x,p.y);
  if (!drag.j) ring[ring.length-1] = ring[0];
  draw();
};
el("map").onlostpointercapture = () => { drag=null; draw(); };
el("reset").onclick = () => {
  geometry = clone(example.geometry);
  el("exclude").checked = true;
  draw();
};
el("exclude").onchange = () => {
  if (!el("exclude").checked) geometry.coordinates.length=1;
  else geometry.coordinates.push(clone(example.geometry.coordinates[1]));
  draw();
};
el("footprints").onchange = draw;
el("toggle").onclick = () => {
  layer = !layer;
  el("consent").checked = false;
  el("approve").disabled = true;
  el("consent").disabled = true;
  draw();
};

async function refresh() {
  const {projects} = await api("list");
  const list = el("savedList");
  list.replaceChildren();
  if (!projects.length) list.append(node("p","Your first saved plan will appear here."));
  for (const p of projects) {
    const row = node("div",undefined,"entry row");
    const info = node("div");
    info.append(node("strong",p.name),
      node("p","Revision "+p.revision+" · "+p.state+" · "+new Date(p.created_at).toLocaleString()));
    const open = node("button","Open");
    open.onclick = () => run(async () => { display(await api("load",{id:p.id})); });
    row.append(info,open);
    list.append(row);
  }
}
el("reload").onclick = () => run(refresh);

function display(data) {
  project = data;
  layer = !!data?.result;
  geometry = clone(data?.survey.geometry || example.geometry);
  show("planner", !data);
  show("edit", !data);
  for (const id of ["review","layers","files","new"]) show(id, !!data);
  set("title",data?.name || "New survey");
  if (data) {
    const s = data.survey;
    const review = data.state==="review", published = data.state==="published";
    set("phase", published?"Published":review?"Awaiting approval":"Planned");
    set("identity",s.assessment_id+" / "+s.survey_id+" · Revision "+s.revision);
    set("settings",s.altitude_m+" m above takeoff · "+s.capture.interval_s+" s interval · "+
      Math.round(s.capture.front_overlap*100)+"% front and "+Math.round(s.capture.side_overlap*100)+"% side overlap");
    set("nextTitle",published?"Approved layer":review?"Review imagery":"Simulate imagery");
    set("nextText",published?"This revision is approved on the local site.":review?
      "Check that the image aligns with this survey before approving.":
      "Generate a synthetic image in this browser and upload it for review.");
    set("meta",data.result ? [data.result.metadata.source,data.result.metadata.acquired_at,
      data.result.metadata.uncertainty].join("\n") : "");
    show("simulate",!data.result);
    show("approvalLabel",review);
    show("approve",review);
    el("consent").checked=false;
    el("approve").disabled=true;
    const coverage = data.plan.coverage;
    set("audit",coverage.missed+" missed out of "+coverage.samples+
      " coverage samples. Preview archives only. Verify exclusion boundaries and keep these files off the controller.");
    el("parts").replaceChildren(...data.plan.parts.map(p => {
      const row = node("div",undefined,"entry row");
      const info = node("div");
      info.append(node("strong",p.part_id+" · "+p.waypoint_count+" photos"),
        node("p",Math.ceil(p.estimated_seconds/60)+" min estimated · "+p.bytes+" bytes"));
      const link = node("a","Download KMZ");
      link.href = endpoint("download",{id:data.id,part:p.part_id});
      link.download = p.name;
      row.append(info,link);
      return row;
    }));
  }
  draw();
  window.scrollTo(0,0);
}

let priorRequest, editing;
function edit(original) {
  if (busy) return;
  const s = original?.survey || example;
  priorRequest = null;
  editing = original;
  show("revisionLabel", !!original);
  el("revise").checked = false;
  set("revisionText","Replace the current survey with revision "+(s.revision+1)+
    ". This withdraws the previous revision and any approved layer from the active site.");
  display(null);
  geometry = clone(s.geometry);
  el("name").value = original ? original.name : "South paddock";
  el("altitude").value = s.altitude_m;
  el("interval").value = s.capture.interval_s;
  el("front").value = Math.round(s.capture.front_overlap*100);
  el("side").value = Math.round(s.capture.side_overlap*100);
  el("battery").value = (s.battery_s || 1800)/60;
  el("limit").value = s.max_waypoints || 500;
  el("exclude").checked = geometry.coordinates.length>1;
  set("status","");
  draw();
}
el("copy").onclick = () => edit(project);
el("new").onclick = () => edit(null);
el("planner").onsubmit = event => {
  event.preventDefault();
  run(async () => {
    const args = {name:el("name").value.trim(),altitude_m:+el("altitude").value,
      interval_s:+el("interval").value,front_overlap:el("front").value/100,
      side_overlap:el("side").value/100,battery_s:el("battery").value*60,
      max_waypoints:+el("limit").value,geometry};
    const contents = JSON.stringify(args);
    if (priorRequest?.contents!==contents) {
      const id = Array.from(crypto.getRandomValues(new Uint8Array(8)),b=>b.toString(16).padStart(2,"0")).join("");
      priorRequest = {contents,id};
    }
    let body;
    if (editing && el("revise").checked) {
      const s = clone(editing.survey);
      s.revision++;
      s.geometry = geometry;
      s.altitude_m = args.altitude_m;
      s.capture = {interval_s:args.interval_s,front_overlap:args.front_overlap,side_overlap:args.side_overlap};
      s.battery_s = args.battery_s;
      s.max_waypoints = args.max_waypoints;
      body = {name:args.name,survey:s};
    } else {
      body = {...args,request_id:priorRequest.id};
    }
    display(await api("create",{},body));
    await refresh();
    return "Survey plan saved.";
  });
};

// Illustrative fields and shelter belts, clipped to the exact survey boundary.
async function syntheticLayer() {
  if (!crypto.subtle) throw new Error("Use HTTPS or localhost to verify the image digest.");
  const canvas = document.createElement("canvas");
  const size = 384;
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  const [w,s,e,n] = bounds();
  ctx.beginPath();
  for (const ring of geometry.coordinates) {
    ring.forEach(([x,y],i) => {
      ctx[i?"lineTo":"moveTo"]((x-w)*size/(e-w),(n-y)*size/(n-s));
    });
    ctx.closePath();
  }
  ctx.clip("evenodd");
  const palette = ["#9da956","#bdad69","#859e5a","#c8b471","#96a44f","#79925d"];
  ctx.rotate(-.21);
  for (let i=0; i<6; ++i) {
    ctx.fillStyle = palette[i];
    ctx.fillRect(i*90-120,0,90,510);
  }
  ctx.fillStyle = "#e0d0a8";
  ctx.fillRect(-140,215,590,9);
  ctx.fillRect(56,0,8,510);
  let seed = 17;
  function random() { seed = (seed*16807)%2147483647; return seed/2147483647; }
  for (let i=0; i<8000; ++i) {
    ctx.fillStyle = random()<.5 ? "#ffffff22":"#0b300f1c";
    ctx.fillRect(random()*550-115,random()*500,2,4);
  }
  for (let i=0; i<125; ++i) {
    const x = random()*520-110;
    const y = [95,200,330][i%3]+25*Math.sin(x/55)+random()*12;
    ctx.beginPath();
    ctx.arc(x,y,4+random()*8,0,Math.PI*2);
    ctx.fillStyle = ["#244d38","#43684a","#315842"][i%3];
    ctx.fill();
  }
  const png = canvas.toDataURL("image/png").split(",")[1];
  const bytes = Uint8Array.from(atob(png), char=>char.charCodeAt(0));
  const digest = await crypto.subtle.digest("SHA-256",bytes);
  const sha256 = Array.from(new Uint8Array(digest), b=>b.toString(16).padStart(2,"0")).join("");
  return {png,sha256,metadata:{bounds:[w,s,e,n],crs:"EPSG:4326",source:"Synthetic canvas",
    acquired_at:new Date().toISOString(),units:"RGB",uncertainty:"Uncalibrated simulation"}};
}
let pendingLayer;
el("simulate").onclick = () => run(async () => {
  const id = project.id;
  if (pendingLayer?.id!==id) pendingLayer = {id,body:await syntheticLayer()};
  display(await api("upload",{id},pendingLayer.body));
  pendingLayer = null;
  await refresh();
  return "Synthetic image ready for review.";
});
el("consent").onchange = () => { el("approve").disabled = !el("consent").checked; };
el("approve").onclick = () => run(async () => {
  if (!el("consent").checked || el("consent").disabled || !layer) throw new Error("Review the image first.");
  display(await api("approve",{id:project.id},{sha256:project.result.sha256}));
  await refresh();
  return "Layer approved for this local survey.";
});
draw();
run(refresh);
</script>
</body>
</html>
