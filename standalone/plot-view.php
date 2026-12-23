<?php
declare(strict_types=1);
if (!defined('STANDALONE_AUTHORIZED') || !STANDALONE_AUTHORIZED) exit;
?>
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vegetation routes · Survey Desk</title>
<?= $iconLinks ?>
<style nonce="<?= $nonce ?>">
*{box-sizing:border-box}body{margin:0;background:#f2f5f0;color:#123c3c;font:15px/1.45 system-ui,sans-serif}
header{color:white;background:#123c3c}header div,main{width:min(1400px,94%);margin:auto}
header div,header b,.row,form,.controls{display:flex;align-items:center;gap:10px}
header div,.row{justify-content:space-between;flex-wrap:wrap}header div{min-height:64px}
header b{font-size:20px;letter-spacing:-.04em}a{color:#cef4b3;text-decoration:none}
main{padding:28px 0}small{letter-spacing:.13em;text-transform:uppercase;font-weight:700;color:#42665c}
h1,h2,p{margin:0}h1{font-size:clamp(24px,3vw,36px);letter-spacing:-.045em}h2{font-size:18px}
button,input{font:inherit;padding:10px 14px;border-radius:9px;border:1px solid #b8cec5;color:inherit;background:white}
button{cursor:pointer;font-weight:650}button:hover{background:#ecf6eb}button:disabled{opacity:.5;cursor:default}
#mission{color:white;background:#006455;border:0;padding:13px 22px}#mission:hover{background:#004c42}
#status{margin:8px 0 20px;color:#466764}#status.error{color:#a52917}
.workspace{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:16px}
[hidden]{display:none!important}
.map,aside{background:white;border-radius:16px;border:1px solid #d4e0d8;overflow:hidden}
.map{position:relative;background:#233f40;min-height:480px;height:65vh;max-height:820px}
canvas{width:100%;height:100%;display:block;touch-action:none;cursor:grab}canvas:active{cursor:grabbing}
.controls{position:absolute;top:14px;left:14px;gap:5px}.controls button{padding:7px 13px}
.credit,.legend{position:absolute;background:#102e30ed;color:white;padding:5px 10px;font-size:12px;pointer-events:none}
.credit{right:0;bottom:0}.legend strong{color:#55baff}.legend em{font-style:normal;color:#ff7859}.legend{bottom:28px;max-width:94%;left:14px;border-radius:6px}.legend b{color:#ffdd67}.legend i{color:#83ffc6;font-style:normal}
aside{padding:18px;display:flex;flex-direction:column;gap:14px;max-height:min(820px,max(65vh,480px))}
form{justify-content:space-between}input{width:78px;padding:8px}form button{padding:8px 12px}
#plots{overflow:auto;min-height:85px}#plots button{display:block;text-align:left;width:100%;margin-bottom:6px}
#plots button[aria-pressed=true]{border-color:#006455;background:#e3f5e8}
#plots span{display:block;font-size:13px;font-weight:400;color:#496860;overflow-wrap:anywhere}
.note{color:#526c68;font-size:13px;margin-top:14px}#tiles{color:#8b4612}
@media(max-width:780px){.workspace{grid-template-columns:1fr}.map{height:49vh;min-height:340px}aside{max-height:400px}header b{font-size:17px}main{padding:18px 0}.credit{font-size:10px}}
.flight{display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:12px 16px;background:white;border:1px solid #d4e0d8;border-radius:12px;margin-bottom:16px}
.flight label{display:flex;gap:8px;align-items:center;font-size:14px}.flight input{width:85px}
#launch[aria-pressed=true]{background:#ffe6b8}#missionStatus{flex-basis:100%;font-size:13px;color:#435f58}
.dot{display:inline-block;width:9px;height:9px;vertical-align:middle;border-radius:50%;background:#0064ee;border:1px solid white}
.photos{padding:10px 12px;background:#eef6ff;border-radius:9px;color:#143e68}
.photos label{display:flex;gap:6px;align-items:center;font-weight:650;cursor:pointer}
.photos input{width:auto;accent-color:#0064ee;margin:0}
.photos p{font-size:12px;margin-top:4px}
aside{overflow:auto}#map.picking{cursor:crosshair}
</style></head>
<body>
<header><div><b><img width="36" height="36" src="loader.php?icon=mark" alt="">Survey Desk</b><a href="loader.php?app=1">Survey planner</a></div></header>
<main>
<div class="row"><div><small>BALMA · Route preview</small><h1>Vegetation surveys</h1></div>
<div class="row"><button id="export" disabled>Export KML ↓</button>
<button id="mission" disabled>DJI KMZ · Review ↓</button></div></div>
<p id="status" role="status">Planning routes…</p>
<div class="flight" id="flight" hidden>
<button id="launch" aria-pressed="false">Set launch on map</button>
<label>Height above takeoff (m) <input id="height" type="number" min="10" max="120" step="0.1" value="60" required></label>
<label>Highest surface above takeoff (m) <input id="highest" type="number" min="0" max="110" step="0.1" placeholder="Required" required></label>
<div id="missionStatus" role="status"></div></div>
<div id="workspace" class="workspace" hidden>
<div class="map">
<canvas id="map" aria-label="Map of imported vegetation and survey routes"></canvas>
<div class="controls"><button id="zoomIn" aria-label="Zoom in">+</button><button id="zoomOut" aria-label="Zoom out">−</button><button id="fit">Fit plots</button></div>
<div class="legend"><i>▰ Vegetation</i> &nbsp; <b>━ Survey</b> &nbsp; <strong>━ Transit &amp; return</strong> &nbsp; <span class="dot"></span> Planned photo &nbsp; ● Start &nbsp; <em>● Last pass</em></div>
<div class="credit">Esri World Imagery · Esri, Maxar, Earthstar Geographics</div>
</div>
<aside><h2>Route spacing</h2>
<form id="options"><label><input id="spacing" type="number" min="3" max="100" value="12" required> metres</label><button>Replan</button></form>
<div class="photos"><label><input type="checkbox" id="showPhotos" checked> <span id="photoCount"></span> planned photos</label>
<p>Every 8 m on survey passes · 2 s at 4 m/s. Preview only. KMZ does not trigger photos.</p></div>
<h2>Plots</h2><div id="plots"></div></aside>
</div>
<p id="tiles" role="status"></p>
<p class="note">Review only. KMZ uses a fixed height above takeoff, including transit and return to waypoint 0. Take off at the marked point. No automatic landing or shutter actions. KML shows an illustrative height above terrain. Verify obstacles, terrain, airspace, route limits, battery and failsafe settings before use. Only polygon holes are excluded.</p>
</main>
<script nonce="<?= $nonce ?>">
const csrf = <?= json_encode($csrf, JSON_HEX_TAG | JSON_THROW_ON_ERROR) ?>;
<?php readfile(__DIR__.'/plot-view.js'); ?>
</script></body></html>
