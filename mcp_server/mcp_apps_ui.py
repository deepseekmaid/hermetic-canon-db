"""SEP-1865 MCP Apps (text/html;profile=mcp-app) Zero-CDN Embedded Interactive UI Suite (v6.0.0 / 3.0.0).

Provides 3 offline, zero-external-URL single-page HTML applications registered under `ui://hermetic/*`:
1. `ui://hermetic/ductus-player.html` — 9-tradition Ritual Ductus single-line stroke player (`#__dp_nib_layer__`).
2. `ui://hermetic/geomancy-chart.html` — 15-slot Medieval Shield Chart + dual-mode 12-House square viewer.
3. `ui://hermetic/cosmic-wheels.html` — Kabbalah 231 Gates K_22 / 72 Shem wheel & PGM Schēmata viewer.
"""
from __future__ import annotations

import re
from typing import Any, Callable

MCP_APP_MIME_TYPE = "text/html;profile=mcp-app"

URI_DUCTUS_PLAYER = "ui://hermetic/ductus-player.html"
URI_GEOMANCY_CHART = "ui://hermetic/geomancy-chart.html"
URI_COSMIC_WHEELS = "ui://hermetic/cosmic-wheels.html"

TOOL_UI_RESOURCE_MAP: dict[str, str] = {
    "compile_ritual_stroke_program": URI_DUCTUS_PLAYER,
    "render_ritual_ductus_svg": URI_DUCTUS_PLAYER,
    "cast_geomancy_chart": URI_GEOMANCY_CHART,
    "derive_kabbalah_shem_72_and_temurah": URI_COSMIC_WHEELS,
    "compute_greek_isopsephy_and_schema": URI_COSMIC_WHEELS,
}


def build_sep1865_tool_meta(resource_uri: str) -> dict[str, Any]:
    """Return dual SEP-1865 `_meta.ui` + compatibility `ui/resourceUri` metadata with locked zero-domain CSP."""
    return {
        "ui": {
            "resourceUri": resource_uri,
            "csp": {
                "connectDomains": [],
                "resourceDomains": [],
                "frameDomains": [],
            },
        },
        "ui/resourceUri": resource_uri,
    }


_SHARED_CSS = """
:root{--bg:#14110e;--panel:#1e1914;--ink:#f3ead8;--muted:#b4a48b;--gold:#d4a84f;--verm:#c9382b;--teal:#4b9c8d;--line:#382e24}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:13px/1.45 ui-serif,Georgia,serif;padding:12px}
header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding-bottom:8px;border-bottom:1px solid var(--line);margin-bottom:10px}
h1{font-size:15px;margin:0;color:var(--gold);letter-spacing:.03em}.badge{font:11px ui-monospace,monospace;padding:2px 7px;border:1px solid var(--line);border-radius:99px;color:var(--muted);background:var(--panel)}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:10px}
button,select,input[type=range]{background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:4px;padding:4px 9px;font-size:12px;cursor:pointer}
button:hover{border-color:var(--gold)}.grid{display:grid;grid-template-columns:minmax(280px,1.35fr) minmax(240px,1fr);gap:10px}
@media(max-width:720px){.grid{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:10px;overflow:hidden}
svg{width:100%;height:auto;display:block;background:#f7efe0;border-radius:4px}
textarea{width:100%;min-height:84px;background:#100d0b;color:var(--ink);border:1px solid var(--line);border-radius:4px;font:11px ui-monospace,monospace;padding:6px;margin-top:6px}
.kv{font:12px ui-monospace,monospace;color:var(--muted);margin:3px 0}.hl{color:var(--gold);font-weight:700}.verm{color:var(--verm);font-weight:700}
details{margin-top:8px}summary{cursor:pointer;color:var(--muted);font-size:12px}
""".strip()

_SHARED_BRIDGE_JS = """
const SVG_NS="http://www.w3.org/2000/svg";
function elSvg(tag,attrs){const n=document.createElementNS(SVG_NS,tag);for(const[k,v]of Object.entries(attrs||{}))n.setAttribute(k,String(v));return n;}
function extractPayload(msg){
  if(!msg)return null;
  let d=typeof msg==="string"?JSON.parse(msg):msg;
  if(d&&d.jsonrpc==="2.0"){
    if(d.method==="ui/notifications/tool-result"||d.method==="notifications/tool-result"){
      const p=d.params||{};
      if(p.structuredContent)return p.structuredContent;
      if(Array.isArray(p.content)){for(const c of p.content){if(c&&typeof c.text==="string"){try{return JSON.parse(c.text);}catch(_){}}}}
      if(p.result)return p.result;
      return p;
    }
    if(d.result){
      const r=d.result;
      if(r.structuredContent)return r.structuredContent;
      if(Array.isArray(r.content)&&r.content[0]&&r.content[0].text){try{return JSON.parse(r.content[0].text);}catch(_){}}
      return r;
    }
    return null;
  }
  return d;
}
function bootMcpBridge(appName,onData,demoObj){
  const statusEl=document.getElementById("mcp-status");
  window.addEventListener("message",(ev)=>{
    try{
      const payload=extractPayload(ev.data);
      if(payload&&typeof payload==="object"){
        statusEl.textContent="MCP Live Result";
        document.getElementById("raw-json").value=JSON.stringify(payload,null,2);
        onData(payload);
      }
    }catch(err){statusEl.textContent="Parse err: "+err.message;}
  });
  document.getElementById("btn-apply-json").onclick=()=>{
    try{const obj=JSON.parse(document.getElementById("raw-json").value);statusEl.textContent="Manual JSON";onData(obj);}
    catch(e){statusEl.textContent="JSON Error: "+e.message;}
  };
  document.getElementById("btn-demo").onclick=()=>{
    statusEl.textContent="Canonical Demo";
    document.getElementById("raw-json").value=JSON.stringify(demoObj,null,2);
    onData(demoObj);
  };
  document.getElementById("raw-json").value=JSON.stringify(demoObj,null,2);
  onData(demoObj);
  try{if(window.parent&&window.parent!==window){window.parent.postMessage({jsonrpc:"2.0",id:1,method:"ui/initialize",params:{protocolVersion:"2025-06-18",appInfo:{name:appName,version:"3.0.0"},appCapabilities:{}}}, "*");}}catch(_){}
}
""".strip()


def _wrap_html(title: str, subtitle: str, controls_html: str, main_html: str, app_js: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;">
<title>{title}</title>
<style>{_SHARED_CSS}</style>
</head>
<body>
<header>
  <div><h1>{title}</h1><div class="kv">{subtitle}</div></div>
  <span class="badge" id="mcp-status">Ready (SEP-1865)</span>
</header>
<div class="bar">{controls_html}<button id="btn-demo" type="button">Demo</button></div>
{main_html}
<details>
  <summary>Paste / Inspect Tool JSON Payload (Offline &amp; Host Dual-Mode)</summary>
  <textarea id="raw-json" spellcheck="false"></textarea>
  <div class="bar" style="margin-top:6px"><button id="btn-apply-json" type="button">Apply JSON</button></div>
</details>
<script>
{_SHARED_BRIDGE_JS}
{app_js}
</script>
</body>
</html>"""


def render_ductus_player_html() -> str:
    """Return `ui://hermetic/ductus-player.html` (9-tradition Ritual Ductus stroke player with `#__dp_nib_layer__`)."""
    controls = (
        '<button id="dp-play" type="button">Play</button>'
        '<button id="dp-prev" type="button">-1</button>'
        '<button id="dp-next" type="button">+1</button>'
        '<button id="dp-reset" type="button">Reset</button>'
        '<select id="dp-speed" aria-label="Playback Speed">'
        '<option value="0.5">0.5x</option><option value="1" selected>1x</option>'
        '<option value="2">2x</option><option value="4">4x</option></select>'
        '<input id="dp-scrub" type="range" min="0" max="1" value="1" style="flex:1;min-width:110px">'
    )
    main = (
        '<div class="grid">'
        '<div class="card"><svg id="dp-svg" viewBox="0 0 1000 1000" aria-label="Ritual Ductus Canvas">'
        '<g id="dp-ghost" opacity="0.18"></g><g id="dp-drawn"></g><g id="__dp_nib_layer__"></g></svg></div>'
        '<div class="card"><div id="dp-meta" class="kv"></div><div id="dp-phases" style="margin-top:8px"></div>'
        '<div id="dp-stroke-info" class="kv" style="margin-top:10px;border-top:1px solid var(--line);padding-top:8px"></div></div>'
        '</div>'
    )
    js = """
const DEMO_DUCTUS={entity_id:"pgm:charakter:apollo_01",tradition_id:"pgm_ancient_papyri",order_mode:"physical_fabrication_order",program:{canvas:{width:1000,height:1000},phases:[
  {phase_id:"p1",title_en:" Phase 1: Outer Consecration Ring",strokes_inline:[{seq_id:1,d:"M 820 500 C 820 676.7 676.7 820 500 820 C 323.3 820 180 676.7 180 500 C 180 323.3 323.3 180 500 180 C 676.7 180 820 323.3 820 500 Z",stroke_role:"compass_circle",ductus_provenance:"primary_manuscript_explicit",note:"Enclosure ring"}]},
  {phase_id:"p2",title_en:"Phase 2: PGM Ring-Tipped Charakter",units:[{strokes:[
    {seq_id:2,d:"M 500 280 L 500 720",stroke_role:"charakter_stroke",ductus_provenance:"attested_scribal_epigraphic",note:"Central axial stem"},
    {seq_id:3,d:"M 330 420 L 670 420",stroke_role:"charakter_stroke",ductus_provenance:"attested_scribal_epigraphic",note:"Upper crossbar"},
    {seq_id:4,d:"M 522 258 C 522 270.2 512.2 280 500 280 C 487.8 280 478 270.2 478 258 C 478 245.8 487.8 236 500 236 C 512.2 236 522 245.8 522 258 Z",stroke_role:"charakter_ringlet",ductus_provenance:"attested_scribal_epigraphic",note:"Apical ringlet (PGM I)"},
    {seq_id:5,d:"M 330 420 C 330 432.2 320.2 442 308 442 C 295.8 442 286 432.2 286 420 C 286 407.8 295.8 398 308 398 C 320.2 398 330 407.8 330 420 Z",stroke_role:"charakter_ringlet",ductus_provenance:"attested_scribal_epigraphic",note:"Left terminal ringlet"},
    {seq_id:6,d:"M 714 420 C 714 432.2 704.2 442 692 442 C 679.8 442 670 432.2 670 420 C 670 407.8 679.8 398 692 398 C 704.2 398 714 407.8 714 420 Z",stroke_role:"charakter_ringlet",ductus_provenance:"attested_scribal_epigraphic",note:"Right terminal ringlet"}
  ]}]}
]}};
let STROKES=[],CUR=0,PROG=1.0,PLAYING=false,RAF=0,LAST_TS=0;
const svg=document.getElementById("dp-svg"),gGhost=document.getElementById("dp-ghost"),gDrawn=document.getElementById("dp-drawn"),gNib=document.getElementById("__dp_nib_layer__"),scrub=document.getElementById("dp-scrub");
function flattenProgram(obj){
  const prog=obj.program||obj;
  const w=(prog.canvas&&prog.canvas.width)||1000,h=(prog.canvas&&prog.canvas.height)||1000;
  svg.setAttribute("viewBox",`0 0 ${w} ${h}`);
  const list=[],phases=prog.phases||[];
  phases.forEach((ph,pi)=>{
    const pTitle=ph.title_en||ph.phase_id||("Phase "+(pi+1));
    (ph.strokes_inline||[]).forEach(s=>list.push({...s,phase_idx:pi,phase_title:pTitle}));
    (ph.units||[]).forEach(u=>(u.strokes||[]).forEach(s=>list.push({...s,phase_idx:pi,phase_title:pTitle})));
  });
  return {list,phases,meta:{eid:obj.entity_id||prog.entity_id||"custom",tid:obj.tradition_id||prog.tradition_id||"9-tradition",total:obj.total_strokes||list.length,svg_path:obj.svg_path||""}};
}
function renderFrame(){
  gDrawn.innerHTML="";gNib.innerHTML="";
  if(!STROKES.length)return;
  for(let i=0;i<CUR;i++){
    gDrawn.appendChild(elSvg("path",{d:STROKES[i].d,fill:"none",stroke:"#231a12","stroke-width":"4.2","stroke-linecap":"round","stroke-linejoin":"round"}));
  }
  const active=STROKES[Math.min(CUR,STROKES.length-1)];
  const pEl=elSvg("path",{d:active.d,fill:"none",stroke:"#c9382b","stroke-width":"5.2","stroke-linecap":"round"});
  gDrawn.appendChild(pEl);
  let len=100;try{len=Math.max(1,pEl.getTotalLength());}catch(_){}
  const drawLen=len*Math.max(0.01,Math.min(1,PROG));
  pEl.setAttribute("stroke-dasharray",`${drawLen} ${len+10}`);
  try{
    const pt=pEl.getPointAtLength(drawLen),pt0=pEl.getPointAtLength(Math.max(0,drawLen-4));
    const ang=Math.atan2(pt.y-pt0.y,pt.x-pt0.x)*180/Math.PI;
    gNib.appendChild(elSvg("circle",{cx:pt.x,cy:pt.y,r:8,fill:"#c9382b",stroke:"#fff","stroke-width":"2"}));
    gNib.appendChild(elSvg("polygon",{points:"-12,-6 11,0 -12,6",fill:"#c9382b",transform:`translate(${pt.x},${pt.y}) rotate(${ang})`}));
  }catch(_){}
  document.querySelectorAll(".ph-pill").forEach((el,idx)=>el.style.borderColor=(idx===active.phase_idx?"#c9382b":"#382e24"));
  document.getElementById("dp-stroke-info").innerHTML=`<div>Stroke <span class="verm">#${active.seq_id||CUR+1}</span> / ${STROKES.length} · <span class="hl">${active.stroke_role||"ductus"}</span></div><div>Phase: ${active.phase_title}</div><div>Provenance: ${active.ductus_provenance||"canonical"}</div><div>Note: ${active.note||"-"}</div>`;
}
function tick(ts){
  if(!PLAYING)return;
  if(!LAST_TS)LAST_TS=ts;
  const spd=parseFloat(document.getElementById("dp-speed").value)||1;
  PROG+=((ts-LAST_TS)/1000)*1.8*spd;LAST_TS=ts;
  if(PROG>=1){
    if(CUR<STROKES.length-1){CUR++;PROG=0.02;scrub.value=String(CUR);}
    else{PROG=1;PLAYING=false;document.getElementById("dp-play").textContent="Play";}
  }
  renderFrame();
  if(PLAYING)RAF=requestAnimationFrame(tick);
}
function loadDuctus(obj){
  PLAYING=false;cancelAnimationFrame(RAF);document.getElementById("dp-play").textContent="Play";
  const {list,phases,meta}=flattenProgram(obj);
  STROKES=list;CUR=Math.max(0,STROKES.length-1);PROG=1;
  gGhost.innerHTML="";
  STROKES.forEach(s=>gGhost.appendChild(elSvg("path",{d:s.d,fill:"none",stroke:"#5c4938","stroke-width":"3"})));
  scrub.max=String(Math.max(0,STROKES.length-1));scrub.value=String(CUR);
  document.getElementById("dp-meta").innerHTML=`Entity: <span class="hl">${meta.eid}</span> · Tradition: <span>${meta.tid}</span> · Strokes: <span class="hl">${meta.total}</span>${STROKES.length?"":" (summary-only payload; pass include_full_program=true for live vectors)"}`;
  const phBox=document.getElementById("dp-phases");phBox.innerHTML="";
  phases.forEach((ph,i)=>{const d=document.createElement("div");d.className="badge ph-pill";d.style.display="block";d.style.marginBottom="4px";d.textContent=`${i+1}. ${ph.title_en||ph.phase_id}`;phBox.appendChild(d);});
  renderFrame();
}
document.getElementById("dp-play").onclick=()=>{if(!STROKES.length)return;if(PLAYING){PLAYING=false;document.getElementById("dp-play").textContent="Play";}else{if(CUR>=STROKES.length-1&&PROG>=1){CUR=0;PROG=0.02;}PLAYING=true;LAST_TS=0;document.getElementById("dp-play").textContent="Pause";RAF=requestAnimationFrame(tick);}};
document.getElementById("dp-prev").onclick=()=>{PLAYING=false;CUR=Math.max(0,CUR-1);PROG=1;scrub.value=String(CUR);renderFrame();};
document.getElementById("dp-next").onclick=()=>{PLAYING=false;CUR=Math.min(Math.max(0,STROKES.length-1),CUR+1);PROG=1;scrub.value=String(CUR);renderFrame();};
document.getElementById("dp-reset").onclick=()=>{PLAYING=false;CUR=0;PROG=1;scrub.value="0";renderFrame();};
scrub.oninput=()=>{PLAYING=false;CUR=parseInt(scrub.value,10)||0;PROG=1;renderFrame();};
bootMcpBridge("hermetic-ductus-player",loadDuctus,DEMO_DUCTUS);
""".strip()
    return _wrap_html(
        "Hermetic Ritual Ductus Player (9 Traditions)",
        "Single-line stroke order & vermilion tangential nib (#__dp_nib_layer__)",
        controls,
        main,
        js,
    )


def render_geomancy_chart_html() -> str:
    """Return `ui://hermetic/geomancy-chart.html` (15-slot Shield Chart + dual-mode 12-House square viewer)."""
    controls = (
        '<button id="gm-toggle-vp" type="button">Toggle Via Puncti</button>'
        '<span class="badge" id="gm-mode-badge">Mode: traditional_cattan</span>'
        '<span class="badge" id="gm-pof-badge">Part of Fortune: H1</span>'
    )
    main = (
        '<div class="grid">'
        '<div class="card"><div class="kv hl">15-Position Shield Chart (Mothers / Daughters / Nieces / Witnesses / Even Judge)</div>'
        '<svg id="gm-shield" viewBox="0 0 640 420" aria-label="Geomancy Shield Chart"></svg></div>'
        '<div class="card"><div class="kv hl">12-House Square Chart &amp; 4 Modes of Perfection</div>'
        '<svg id="gm-houses" viewBox="0 0 420 420" aria-label="Geomancy 12-House Chart"></svg>'
        '<div id="gm-summary" class="kv" style="margin-top:8px"></div></div>'
        '</div>'
    )
    js = """
const DEMO_GEO={tradition_id:"medieval_geomancy",house_mapping_mode:"traditional_cattan",querent_house:1,quesited_house:7,
  shield_chart:{
    "1":{latin_name:"Via",rows_fire_air_water_earth:[1,1,1,1]},"2":{latin_name:"Populus",rows_fire_air_water_earth:[2,2,2,2]},
    "3":{latin_name:"Fortuna Major",rows_fire_air_water_earth:[2,2,1,1]},"4":{latin_name:"Acquisitio",rows_fire_air_water_earth:[2,1,2,1]},
    "5":{latin_name:"Puer",rows_fire_air_water_earth:[1,2,2,2]},"6":{latin_name:"Puella",rows_fire_air_water_earth:[1,2,1,2]},
    "7":{latin_name:"Amissio",rows_fire_air_water_earth:[1,2,1,1]},"8":{latin_name:"Albus",rows_fire_air_water_earth:[2,2,1,2]},
    "9":{latin_name:"Via",rows_fire_air_water_earth:[1,1,1,1]},"10":{latin_name:"Conjunctio",rows_fire_air_water_earth:[2,1,1,2]},
    "11":{latin_name:"Rubeus",rows_fire_air_water_earth:[2,1,2,2]},"12":{latin_name:"Fortuna Minor",rows_fire_air_water_earth:[1,1,2,2]},
    "13":{latin_name:"Carcer",rows_fire_air_water_earth:[1,2,2,1]},"14":{latin_name:"Tristitia",rows_fire_air_water_earth:[2,2,2,1]},
    "15":{latin_name:"Populus",rows_fire_air_water_earth:[2,2,2,2],can_be_judge:true}
  },
  house_chart:{
    "1":{latin_name:"Via",rows_fire_air_water_earth:[1,1,1,1]},"2":{latin_name:"Populus",rows_fire_air_water_earth:[2,2,2,2]},
    "3":{latin_name:"Fortuna Major",rows_fire_air_water_earth:[2,2,1,1]},"4":{latin_name:"Acquisitio",rows_fire_air_water_earth:[2,1,2,1]},
    "5":{latin_name:"Puer",rows_fire_air_water_earth:[1,2,2,2]},"6":{latin_name:"Puella",rows_fire_air_water_earth:[1,2,1,2]},
    "7":{latin_name:"Via",rows_fire_air_water_earth:[1,1,1,1]},"8":{latin_name:"Albus",rows_fire_air_water_earth:[2,2,1,2]},
    "9":{latin_name:"Via",rows_fire_air_water_earth:[1,1,1,1]},"10":{latin_name:"Conjunctio",rows_fire_air_water_earth:[2,1,1,2]},
    "11":{latin_name:"Rubeus",rows_fire_air_water_earth:[2,1,2,2]},"12":{latin_name:"Fortuna Minor",rows_fire_air_water_earth:[1,1,2,2]}
  },
  querent_vs_quesited:{querent_house:1,quesited_house:7,perfections:[{mode:"Occupation",summary:"Via occupies both H1 and H7"}]},
  via_puncti:{active_via_puncti_paths:[[15,13,9,1]],passive_even_parity_paths:[[15,14,12,7]]},
  chart_numerics:{twelve_houses_point_sum:74,balance_vs_96:-22,part_of_fortune_house:3}
};
let SHOW_VP=true,CUR_GEO=DEMO_GEO;
function drawDots(svg,cx,cy,rows,scale,col){
  (rows||[2,2,2,2]).forEach((cnt,ri)=>{
    const y=cy+(ri-1.5)*11*scale;
    if(cnt===1){svg.appendChild(elSvg("circle",{cx,cy:y,r:2.7*scale,fill:col}));}
    else{svg.appendChild(elSvg("circle",{cx:cx-5*scale,cy:y,r:2.7*scale,fill:col}));svg.appendChild(elSvg("circle",{cx:cx+5*scale,cy:y,r:2.7*scale,fill:col}));}
  });
}
function renderGeomancy(data){
  CUR_GEO=data;
  const sc=data.shield_chart||{},hc=data.house_chart||sc;
  const mode=data.house_mapping_mode||"traditional_cattan";
  const pof=(data.chart_numerics&&data.chart_numerics.part_of_fortune_house)||1;
  document.getElementById("gm-mode-badge").textContent="Mode: "+mode;
  document.getElementById("gm-pof-badge").textContent=`96-Pt Part of Fortune: H${pof} (⊕)`;
  const sSvg=document.getElementById("gm-shield");sSvg.innerHTML="";
  const coords={};
  for(let i=1;i<=8;i++){const x=640-((i-0.5)*(600/8))-20;coords[i]=[x,62];}
  for(let i=9;i<=12;i++){const idx=i-9;const x=640-((idx+0.5)*(600/4))-20;coords[i]=[x,168];}
  coords[13]=[455,270];coords[14]=[185,270];coords[15]=[320,362];
  for(let i=1;i<=15;i++){
    const[x,y]=coords[i],f=sc[String(i)]||{};
    const w=i<=8?68:(i<=12?136:160);
    sSvg.appendChild(elSvg("rect",{x:x-w/2,y:y-40,width:w,height:80,rx:5,fill:i===15?"#efe0c2":"#fbf5e8",stroke:"#4c3a28","stroke-width":i===15?"2.2":"1.2"}));
    const lbl=elSvg("text",{x,y:y-25,"text-anchor":"middle","font-size":"9.5",fill:"#6b533b"});lbl.textContent=`#${i} ${(f.latin_name||"").slice(0,11)}`;sSvg.appendChild(lbl);
    drawDots(sSvg,x,y+5,f.rows_fire_air_water_earth,0.95,i===15?"#c9382b":"#231a12");
  }
  if(SHOW_VP&&data.via_puncti){
    const drawPaths=(paths,stroke,dash)=>{(paths||[]).forEach(p=>{for(let k=0;k<p.length-1;k++){const a=coords[p[k]],b=coords[p[k+1]];if(a&&b){const ln=elSvg("line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke,"stroke-width":"2.6",opacity:"0.82"});if(dash)ln.setAttribute("stroke-dasharray",dash);sSvg.appendChild(ln);}}});};
    drawPaths(data.via_puncti.passive_even_parity_paths,"#5b7083","5 4");
    drawPaths(data.via_puncti.active_via_puncti_paths,"#c9382b","");
  }
  const hSvg=document.getElementById("gm-houses");hSvg.innerHTML="";
  hSvg.appendChild(elSvg("rect",{x:15,y:15,width:390,height:390,fill:"#fbf5e8",stroke:"#3a2b1c","stroke-width":"2"}));
  hSvg.appendChild(elSvg("rect",{x:135,y:135,width:150,height:150,fill:"#efe2c8",stroke:"#3a2b1c","stroke-width":"1.6"}));
  [[15,15,135,135],[405,15,285,135],[15,405,135,285],[405,405,285,285],[210,15,135,135],[210,15,285,135],[15,210,135,135],[15,210,135,285],[210,405,135,285],[210,405,285,285],[405,210,285,135],[405,210,285,285]].forEach(l=>hSvg.appendChild(elSvg("line",{x1:l[0],y1:l[1],x2:l[2],y2:l[3],stroke:"#6b533b","stroke-width":"1.1"})));
  const hPos={1:[65,210],2:[55,315],3:[105,365],4:[210,355],5:[315,365],6:[365,315],7:[355,210],8:[365,105],9:[315,55],10:[210,65],11:[105,55],12:[55,105]};
  const qv=data.querent_vs_quesited||{},qr=qv.querent_house||1,qs=qv.quesited_house||7;
  for(let h=1;h<=12;h++){
    const[hx,hy]=hPos[h],hf=hc[String(h)]||{};
    const isQ=(h===qr||h===qs);
    const t=elSvg("text",{x:hx,y:hy-20,"text-anchor":"middle","font-size":"9.5","font-weight":isQ?"700":"400",fill:isQ?"#c9382b":"#4c3a28"});
    t.textContent=`H${h}${h===pof?" ⊕":""}`;hSvg.appendChild(t);
    drawDots(hSvg,hx,hy+4,hf.rows_fire_air_water_earth,0.75,isQ?"#c9382b":"#231a12");
  }
  const j=sc["15"]||{};
  const jt=elSvg("text",{x:210,y:162,"text-anchor":"middle","font-size":"11","font-weight":"700",fill:"#3a2b1c"});jt.textContent=`Judge: ${j.latin_name||"-"}`;hSvg.appendChild(jt);
  drawDots(hSvg,210,212,j.rows_fire_air_water_earth,1.0,"#c9382b");
  const perfs=qv.perfections||[];
  if(perfs.length&&hPos[qr]&&hPos[qs]&&qr!==qs){
    hSvg.appendChild(elSvg("line",{x1:hPos[qr][0],y1:hPos[qr][1],x2:hPos[qs][0],y2:hPos[qs][1],stroke:"#2f855a","stroke-width":"2.8","stroke-dasharray":"6 3"}));
  }
  const num=data.chart_numerics||{};
  document.getElementById("gm-summary").innerHTML=`Querent H${qr} vs Quesited H${qs} · Perfections: <span class="hl">${perfs.map(p=>p.mode).join(", ")||"None"}</span> · 12-House Sum: <span class="hl">${num.twelve_houses_point_sum||"-"}</span> (vs 96: ${num.balance_vs_96||0})`;
}
document.getElementById("gm-toggle-vp").onclick=()=>{SHOW_VP=!SHOW_VP;renderGeomancy(CUR_GEO);};
bootMcpBridge("hermetic-geomancy-chart",renderGeomancy,DEMO_GEO);
""".strip()
    return _wrap_html(
        "Medieval Geomancy Shield & 12-House Viewer",
        "F_2^4 15-position shield, active/passive Via Puncti, 4 Modes of Perfection & 96-point Part of Fortune",
        controls,
        main,
        js,
    )


def render_cosmic_wheels_html() -> str:
    """Return `ui://hermetic/cosmic-wheels.html` (Kabbalah 231 Gates K_22 / 72 Shem wheel & PGM Schēmata viewer)."""
    controls = (
        '<button id="cw-tab-kab" type="button">Kabbalah 231 Gates &amp; 72 Shem</button>'
        '<button id="cw-tab-pgm" type="button">PGM Isopsephy &amp; Schēmata</button>'
        '<span class="badge" id="cw-hover">Hover gate chord, sector, or palindrome wing</span>'
    )
    main = (
        '<div class="grid">'
        '<div class="card"><svg id="cw-svg" viewBox="0 0 560 560" aria-label="Cosmic Wheel and Schema Canvas"></svg></div>'
        '<div class="card"><div id="cw-details" class="kv"></div></div>'
        '</div>'
    )
    js = """
const HEB22=["א","ב","ג","ד","ה","ו","ז","ח","ט","י","כ","ל","מ","נ","ס","ע","פ","צ","ק","ר","ש","ת"];
const DEMO_CW={
  tradition_id:"pgm_ancient_papyri",
  shem_72_matches:[{name_index:1,raw_wlc_triplet:"והו",latin_transliteration:"Vehu",gematria_standard:17,psalm_osis_id:"Ps.3.4",witness_id:"morphhb_wlc"}],
  temurah_result:{normalized_hebrew:"יהוה",cipher:"atbash",transformed_hebrew:"מצפץ",source_gematria:26,transformed_gematria:300},
  isopsephy:{normalized_greek:"ΑΒΛΑΝΑΘΑΝΑΛΒΑ",letter_count:13,total_value:179,digital_root:8,is_palindrome:true,vowel_counts:{"Α":6,"Ε":0,"Η":0,"Ι":0,"Ο":0,"Υ":0,"Ω":0}},
  schema_formation:{schema_kind:"pterygoma_triangle",base_formula:"ΑΒΛΑΝΑΘΑΝΑΛΒΑ",is_palindrome:true,reduction_rule:"dual_end_symmetric_palindrome_wing",rows:["ΑΒΛΑΝΑΘΑΝΑΛΒΑ","ΒΛΑΝΑΘΑΝΑΛΒ","ΛΑΝΑΘΑΝΑΛ","ΑΝΑΘΑΝΑ","ΝΑΘΑΝ","ΑΘΑ","Θ"]},
  equal_isopsephy_canon_voces:[{voces_id:"pgm:voces:ablanathanalba",greek_formula:"ΑΒΛΑΝΑΘΑΝΑΛΒΑ",isopsephy_value:179,locator:"PGM VI.42"}]
};
let MODE="kab",STATE=DEMO_CW;
const svg=document.getElementById("cw-svg"),hoverEl=document.getElementById("cw-hover"),detEl=document.getElementById("cw-details");
function drawKabbalah(d){
  svg.innerHTML="";
  const cx=280,cy=280,r72o=252,r72i=212,r22=182;
  const activeIdx=(d.shem_72_matches&&d.shem_72_matches[0]&&d.shem_72_matches[0].name_index)||1;
  for(let k=1;k<=72;k++){
    const a0=((k-1)/72)*Math.PI*2-Math.PI/2,a1=(k/72)*Math.PI*2-Math.PI/2;
    const x1=cx+r72o*Math.cos(a0),y1=cy+r72o*Math.sin(a0),x2=cx+r72o*Math.cos(a1),y2=cy+r72o*Math.sin(a1);
    const x3=cx+r72i*Math.cos(a1),y3=cy+r72i*Math.sin(a1),x4=cx+r72i*Math.cos(a0),y4=cy+r72i*Math.sin(a0);
    const isHit=(k===activeIdx);
    const p=elSvg("path",{d:`M ${x1} ${y1} A ${r72o} ${r72o} 0 0 1 ${x2} ${y2} L ${x3} ${y3} A ${r72i} ${r72i} 0 0 0 ${x4} ${y4} Z`,fill:isHit?"#c9382b":(k%2?"#efe0c2":"#f8efdc"),stroke:"#5c4938","stroke-width":"0.8"});
    p.onmouseenter=()=>{hoverEl.textContent=`Shem #${k} sector (Exod 14:19-21 boustrophedon)`;};
    svg.appendChild(p);
  }
  const pts=HEB22.map((ch,i)=>{const a=(i/22)*Math.PI*2-Math.PI/2;return[cx+r22*Math.cos(a),cy+r22*Math.sin(a),ch];});
  let gateNo=0;
  for(let i=0;i<22;i++){
    for(let j=i+1;j<22;j++){
      gateNo++;const gId=gateNo,pair=pts[i][2]+pts[j][2];
      const ln=elSvg("line",{x1:pts[i][0],y1:pts[i][1],x2:pts[j][0],y2:pts[j][1],stroke:"#7d6347","stroke-width":"0.55",opacity:"0.32"});
      ln.onmouseenter=()=>{ln.setAttribute("stroke","#c9382b");ln.setAttribute("stroke-width","2.2");ln.setAttribute("opacity","1");hoverEl.textContent=`231 Gates #${gId}: ${pair} (Sefer Yetzirah 2:4)`;};
      ln.onmouseleave=()=>{ln.setAttribute("stroke","#7d6347");ln.setAttribute("stroke-width","0.55");ln.setAttribute("opacity","0.32");};
      svg.appendChild(ln);
    }
  }
  pts.forEach(([x,y,ch])=>{
    svg.appendChild(elSvg("circle",{cx:x,cy:y,r:12,fill:"#231a12",stroke:"#d4a84f","stroke-width":"1.4"}));
    const t=elSvg("text",{x,y:y+5,"text-anchor":"middle","font-size":"14",fill:"#f7efe0"});t.textContent=ch;svg.appendChild(t);
  });
  const m=(d.shem_72_matches&&d.shem_72_matches[0])||{},tm=d.temurah_result||{};
  detEl.innerHTML=`<div class="hl">Classical Kabbalah — K_22 (231 Gates) &amp; 72 Shem Wheel</div>
  <div>Active Shem: <span class="verm">#${m.name_index||1} ${m.raw_wlc_triplet||"והו"}</span> (${m.latin_transliteration||"-"}) · Gematria: ${m.gematria_standard||"-"} · Psalm: ${m.psalm_osis_id||"-"}</div>
  <div>Temurah (${tm.cipher||"atbash"}): <span class="hl">${tm.normalized_hebrew||"-"}</span> → <span class="hl">${tm.transformed_hebrew||"-"}</span></div>`;
}
function drawPgm(d){
  svg.innerHTML="";
  const iso=d.isopsephy||{},sf=d.schema_formation||{};
  const rows=sf.rows||(iso.normalized_greek?[iso.normalized_greek]:["ΑΒΛΑΝΑΘΑΝΑΛΒΑ"]);
  const isPal=Boolean(iso.is_palindrome||sf.is_palindrome);
  const nRows=rows.length;
  rows.forEach((rStr,ri)=>{
    const chars=[...rStr],y=65+ri*Math.min(56,430/Math.max(1,nRows));
    const step=Math.min(34,480/Math.max(1,chars.length));
    const x0=280-((chars.length-1)*step)/2;
    chars.forEach((ch,ci)=>{
      const x=x0+ci*step,mirror=(ci===0||ci===chars.length-1)&&isPal;
      const c=elSvg("circle",{cx:x,cy:y,r:13,fill:mirror?"#f3d5b5":"#fbf5e8",stroke:mirror?"#c9382b":"#5c4938","stroke-width":mirror?"2":"1.1"});
      c.onmouseenter=()=>{hoverEl.textContent=`Row ${ri+1}/${nRows} [${ci+1}]: ${ch}${isPal?" (Palindrome Wing)":""}`;};
      svg.appendChild(c);
      const t=elSvg("text",{x,y:y+4.5,"text-anchor":"middle","font-size":"13","font-weight":"700",fill:mirror?"#c9382b":"#231a12"});t.textContent=ch;svg.appendChild(t);
    });
  });
  const peers=(d.equal_isopsephy_canon_voces||[]).map(p=>`${p.greek_formula} (${p.locator})`).join("; ")||"None";
  detEl.innerHTML=`<div class="hl">PGM Milesian Isopsephy &amp; Schēmata</div>
  <div>Formula: <span class="hl">${iso.normalized_greek||sf.base_formula||"(target lookup)"}</span> · Value: <span class="verm">${iso.total_value||d.target_isopsephy||"-"}</span> · Digital Root: ${iso.digital_root||"-"}</div>
  <div>Palindrome: <span class="hl">${isPal?"Yes (Wing Highlighted)":"No"}</span> · Schema: ${sf.schema_kind||"inline"}</div>
  <div>Equal-Isopsephy Canon Voces: ${peers}</div>`;
}
function renderCosmic(data){
  STATE=data;
  if(data.tradition_id==="pgm_ancient_papyri"||data.isopsephy||data.target_isopsephy)MODE="pgm";
  else if(data.tradition_id==="kabbalah_sefer_yetzirah"||data.shem_72_matches)MODE="kab";
  if(MODE==="pgm")drawPgm(STATE);else drawKabbalah(STATE);
}
document.getElementById("cw-tab-kab").onclick=()=>{MODE="kab";drawKabbalah(STATE);};
document.getElementById("cw-tab-pgm").onclick=()=>{MODE="pgm";drawPgm(STATE);};
bootMcpBridge("hermetic-cosmic-wheels",renderCosmic,DEMO_CW);
""".strip()
    return _wrap_html(
        "Kabbalah 231 Gates / 72 Shem & PGM Schēmata Viewer",
        "Interactive K_22 chord wheel, 72 Shem sectors & Greek Isopsephy palindrome wing formations",
        controls,
        main,
        js,
    )


UI_RESOURCES: dict[str, tuple[str, str, str, Callable[[], str]]] = {
    URI_DUCTUS_PLAYER: (
        "ductus-player",
        "Hermetic Ritual Ductus Player (9 Traditions)",
        "Zero-CDN SEP-1865 interactive single-line stroke order player with 0.5x-4x speed & vermilion tangential nib.",
        render_ductus_player_html,
    ),
    URI_GEOMANCY_CHART: (
        "geomancy-chart",
        "Medieval Geomancy Shield & 12-House Chart Viewer",
        "Zero-CDN SEP-1865 15-position shield chart, dual-mode 12-house square, 4 Perfections, Via Puncti & 96-pt Part of Fortune.",
        render_geomancy_chart_html,
    ),
    URI_COSMIC_WHEELS: (
        "cosmic-wheels",
        "Kabbalah 231 Gates / 72 Shem & PGM Schēmata Viewer",
        "Zero-CDN SEP-1865 K_22 231 Gates wheel, 72 Shem HaMephorash wheel & Greek Milesian Isopsephy Schēmata viewer.",
        render_cosmic_wheels_html,
    ),
}


def verify_zero_external_urls(html_text: str) -> None:
    """Assert zero external http(s):// URLs exist in an MCP App HTML string (allowing only W3C SVG namespace)."""
    cleaned = html_text.replace("http://www.w3.org/2000/svg", "")
    hits = re.findall(r"https?://[^\s\"'<>]+", cleaned, flags=re.IGNORECASE)
    if hits:
        raise AssertionError(f"External URL forbidden in SEP-1865 offline MCP App: {hits}")


def _self_test() -> None:
    assert len(UI_RESOURCES) == 3
    for uri, (name, title, desc, fn) in UI_RESOURCES.items():
        html = fn()
        assert html.startswith("<!doctype html>") and "</html>" in html
        assert 'addEventListener("message"' in html
        assert "ui/notifications/tool-result" in html
        verify_zero_external_urls(html)
        if uri == URI_DUCTUS_PLAYER:
            assert "__dp_nib_layer__" in html
    for tool_name, uri in TOOL_UI_RESOURCE_MAP.items():
        meta = build_sep1865_tool_meta(uri)
        assert meta["ui"]["resourceUri"] == uri
        assert meta["ui/resourceUri"] == uri
        assert meta["ui"]["csp"] == {"connectDomains": [], "resourceDomains": [], "frameDomains": []}
    print("[PASS] mcp_apps_ui self-test: 3/3 SEP-1865 zero-CDN MCP Apps verified")


if __name__ == "__main__":
    _self_test()
