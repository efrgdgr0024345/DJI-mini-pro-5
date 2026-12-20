"use strict";
const byId = id => document.getElementById(id);
const put = (id, value) => { byId(id).textContent = value; };
const show = (id, enabled) => { byId(id).toggleAttribute("hidden", !enabled); };
const make = (tag, text) => {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
};
const stages = ["Plan", "Transfer", "Import", "Process", "Upload", "Review"];
const actions = [
  ["Prepare survey", "Check the synthetic boundary and exclusion before planning the photo passes.", "plan", "Generate plan"],
  ["Check the route", "Inspect the passes and any coverage gaps before copying the preview to a simulated RC 2.", "transfer", "Transfer to simulator", "disconnect", "Simulate USB disconnect"],
  ["Awaiting photos", "Insert the simulated card to match photos to this survey. No aircraft is connected.", "import", "Insert synthetic card"],
  ["Process photos", "Build a local imagery layer from matched captures. Raw images stay on this computer.", "process", "Build preview", "import", "Reinsert same card"],
  ["Send for review", "Upload the preview to the local BAL site. It stays private until approved.", "upload", "Upload preview", "interrupt", "Simulate interruption"],
  ["Review imagery", "Check alignment and assignment before publishing this revision to the local fixture.", "approve", "Approve and publish"],
  ["Layer published", "The approved layer belongs to this assessment. Field acceptance remains outstanding.", "new", "New assessment"]
];
const eventLabels = {plan:"Plan", transfer:"Transfer", disconnect:"USB disconnect",
  import:"Card inserted", process:"Processing", upload:"Layer upload", interrupt:"Upload interruption",
  approve:"Assessor approval", new:"New assessment", devices:"Windows devices"};
let current, busy = false, layer = false, stage = 0;

function draw(data) {
  const plot = byId("plot");
  plot.replaceChildren();
  const features = data.preview?.features || [];
  const rings = data.geometry.coordinates;
  const pts = rings[0];
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const midX = (Math.max(...xs) + Math.min(...xs))/2;
  const midY = (Math.max(...ys) + Math.min(...ys))/2;
  const cos = Math.cos(midY * Math.PI/180);
  const scale = Math.min(480 / ((Math.max(...xs) - Math.min(...xs)) * cos),
                         280 / (Math.max(...ys) - Math.min(...ys)));
  function xy([x,y]) {
    return [300 + (x-midX)*cos*scale, 185 - (y-midY)*scale];
  }
  function svg(tag, props, parent=plot) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, val] of Object.entries(props)) el.setAttribute(key, val);
    parent.append(el);
  }
  function line(coords) { return "M" + coords.map(p => xy(p).join(",")).join("L"); }
  rings.forEach((ring, i) => svg("path", {
    d:line(ring)+"Z", stroke:i ? "#a74927" : "#165b47", "stroke-width":2,
    fill:i ? "#ffd5b7" : "#bfdbbe"
  }));
  let gaps = 0;
  for (const f of features) {
    const kind = f.properties.kind, c = f.geometry.coordinates;
    if (f.geometry.type === "Point") {
      const [cx,cy] = xy(c);
      if (kind === "gap") gaps++;
      svg("circle", {cx, cy, r:2.4, fill:kind === "gap" ? "#b92b04" : "#185361"});
    } else if (kind === "footprint") {
      svg("path", {d:line(c[0]), fill:"none", stroke:"#1c5366", "stroke-opacity":.13, "stroke-width":.6});
    } else if (kind === "track") {
      svg("path", {d:line(c), fill:"none", stroke:"#085974", "stroke-width":1.6});
    }
  }
  show("toggle", !!data.preview_png);
  show("plot", !layer);
  show("layer", layer);
  const raster = byId("layer");
  raster.replaceChildren();
  if (layer) {
    const [w,s,e,n] = data.metadata?.bounds || [0,0,3,3];
    const [x,y] = xy([w,n]);
    const [right,bottom] = xy([e,s]);
    svg("image", {id:"image", href:data.preview_png, x, y, width:right-x, height:bottom-y,
                  preserveAspectRatio:"none"}, raster);
    rings.forEach((ring, i) => svg("path", {
      d:line(ring)+"Z", stroke:i ? "#a74927" : "#165b47", "stroke-width":2,
      fill:i ? "#ffd5b7" : "none"
    }, raster));
  }
  put("toggle", layer ? "Show track" : "Show layer");
  put("maptitle", layer ? "Imagery preview" : features.length ? "Planned passes" : "Survey boundary");
  put("legend", layer ? "Synthetic imagery" : features.length ?
    "Blue track · Orange exclusion · " + gaps + " gap points" : "Green survey area · Orange exclusion");
}

function render(data) {
  current = data;
  layer = !!data.preview_png;
  draw(data);
  stage = {idle:0, planned:1, transferred:1, awaiting_photos:2,
           processing:data.ready_to_upload ? 4 : 3, review:5, published:6}[data.state];
  put("mode", data.diagnostics.demo ? "UI simulator" : "Synthetic survey");
  put("assessment", "Assessment " + data.assessment_id);
  put("metadata", "Survey " + data.survey_id + "  /  Revision " + data.revision +
      (data.altitude_m ? "  /  " + data.altitude_m + " m above takeoff" : ""));
  byId("steps").replaceChildren(...stages.map((name, i) => {
    const li = make("li", name);
    if (stage === i) li.setAttribute("aria-current", "step");
    if (stage > i) li.className = "done";
    return li;
  }));
  const [title, description, command, label, event, secondary] = actions[stage];
  put("counter", stage === 6 ? "Complete" : "Step " + (stage+1) + " of 6");
  put("title", title);
  put("description", description);
  put("message", (data.message || "") + (data.upload_offset && stage === 4 ?
    " Saved " + data.upload_offset + " bytes." : ""));
  put("error", data.error || "");
  show("error", !!data.error);
  put("next", data.error === "DISCONNECTED" ? "Reconnect and retry" :
    data.error === "INTERRUPTED" ? "Resume upload" : label);
  byId("next").onclick = () => run(command);
  show("event", !!event && !data.error);
  put("event", secondary || "");
  byId("event").onclick = () => run(event);
  show("confirm", stage === 5);
  byId("approved").checked = false;
  show("login", false);
  if (data.map_url) {
    const url = new URL(data.map_url);
    if (url.hostname === "127.0.0.1" && url.protocol === "http:") {
      byId("map").href = url.href;
      put("token", data.assessor_token);
      show("login", true);
    }
  } else {
    put("token", "");
    byId("map").removeAttribute("href");
  }
  byId("counts").replaceChildren(...["parts","imported","duplicates","held"].map(key => {
    const node = make("span", key[0].toUpperCase() + key.slice(1));
    node.prepend(make("b", data[key]));
    return node;
  }));
  show("parts", data.part_details?.length);
  byId("partlist").replaceChildren(...(data.part_details || []).map(p =>
    make("p", p.part_id + " · " + p.waypoint_count + " photos · " +
      Math.ceil(p.estimated_seconds/60) + " min · " + p.state)));
  byId("activity").replaceChildren(...data.diagnostics.events.map(event => {
    const li = make("li", event.utc.slice(11,19));
    li.append(make("span", eventLabels[event.action]), make("b", event.outcome));
    return li;
  }));
  if (!data.diagnostics.events.length) byId("activity").append(make("li", "Ready for a synthetic survey."));
  put("report", JSON.stringify(data.diagnostics, null, 2));
}

function controls() {
  byId("next").disabled = busy || (stage === 5 && !byId("approved").checked);
  byId("event").disabled = busy;
  byId("approved").disabled = busy;
}
async function run(action) {
  if (busy) return;
  busy = true;
  controls();
  put("next", "Working…");
  try {
    const request = await fetch("/action/" + action, {
      method:"POST", headers:{"X-Companion":"1", "X-View":current?.stamp || ""}
    });
    const data = await request.json();
    if (!request.ok) throw new Error(data.failure);
    render(data);
  } catch (err) {
    put("error", action + " failed (" + err.message + "). Check the local session and refresh.");
    show("error", true);
    show("event", false);
    show("confirm", false);
    stage = -1;
    put("next", "Refresh status");
    byId("next").onclick = () => run("status");
  } finally {
    busy = false;
    controls();
  }
}
byId("approved").onchange = controls;
byId("toggle").onclick = () => { layer = !layer; draw(current); };
byId("diagnostics").onclick = async () => {
  document.querySelector("dialog").showModal();
  byId("save").disabled = true;
  try {
    const request = await fetch("/diagnostics", {method:"POST", headers:{"X-Companion":"1"}});
    put("report", JSON.stringify(await request.json(), null, 2));
    byId("save").disabled = false;
  } catch {
    put("report", "Local companion unavailable.");
  }
};
byId("close").onclick = () => document.querySelector("dialog").close();
byId("save").onclick = () => {
  const file = new Blob([byId("report").textContent], {type:"application/json"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "survey-diagnostics.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
run("status");
