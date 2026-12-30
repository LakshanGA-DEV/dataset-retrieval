(function(){
"use strict";
var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
function $(s){return document.querySelector(s)}
function el(tag,cls,html){var e=document.createElement(tag);if(cls)e.className=cls;if(html!=null)e.innerHTML=html;return e}
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]})}
function fmt(n){return n.toLocaleString("en-IN")}

/* ---------- scroll progress + reveal ---------- */
var prog=$("#progress");
window.addEventListener("scroll",function(){
  var h=document.documentElement;
  prog.style.width=(h.scrollTop/(h.scrollHeight-h.clientHeight)*100)+"%";
},{passive:true});
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add("in");io.unobserve(e.target)}})},{threshold:.08,rootMargin:"0px 0px -6% 0px"});
document.querySelectorAll(".reveal").forEach(function(n){io.observe(n)});

/* ---------- marquee ---------- */
(function(){
  var words=["Search","Dedupe","Explain","Compare","Inspect","Cite","Export"];
  var half=words.concat(words).map(function(w){return "<span>"+w+"</span><i>✦</i>"}).join("");
  $("#marqueeTrack").innerHTML=half+half;
})();

/* ---------- contour canvas ---------- */
(function(){
  var cv=$("#contours"),ctx=cv.getContext("2d"),W,H,t=0,raf=null;
  var peaks=[{x:.80,y:.30,r:1.0},{x:.16,y:.82,r:.72},{x:.55,y:.95,r:.5}];
  function resize(){var r=cv.parentElement.getBoundingClientRect();W=cv.width=r.width*devicePixelRatio;H=cv.height=r.height*devicePixelRatio}
  resize();window.addEventListener("resize",resize);
  function draw(){
    ctx.clearRect(0,0,W,H);
    var dpr=devicePixelRatio;
    peaks.forEach(function(p,pi){
      var cx=p.x*W+Math.sin(t*.00022+pi*2)*14*dpr, cy=p.y*H+Math.cos(t*.00018+pi)*10*dpr;
      for(var i=1;i<=11;i++){
        var base=i*46*dpr*p.r;
        ctx.beginPath();
        for(var a=0;a<=Math.PI*2+.1;a+=.07){
          var wob=1+.16*Math.sin(a*3+pi*1.7+t*.0003)+.09*Math.sin(a*5-pi);
          var x=cx+Math.cos(a)*base*wob*1.35, y=cy+Math.sin(a)*base*wob*.82;
          if(a===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
        }
        ctx.closePath();
        ctx.strokeStyle=i%4===0?"rgba(255,106,77,.34)":"rgba(120,205,195,.20)";
        ctx.lineWidth=(i%4===0?1.4:1)*dpr;
        ctx.stroke();
      }
      ctx.beginPath();ctx.arc(cx,cy,4*dpr,0,7);ctx.fillStyle="#ff6a4d";ctx.fill();
      ctx.beginPath();ctx.arc(cx,cy,11*dpr,0,7);ctx.strokeStyle="rgba(255,106,77,.55)";ctx.lineWidth=1.2*dpr;ctx.stroke();
    });
    /* dashed route between peaks */
    ctx.beginPath();
    ctx.setLineDash([7*dpr,8*dpr]);ctx.lineDashOffset=-t*.02*dpr;
    ctx.strokeStyle="rgba(255,194,75,.55)";ctx.lineWidth=1.6*dpr;
    var pts=peaks.map(function(p){return[p.x*W,p.y*H]});
    ctx.moveTo(pts[1][0],pts[1][1]);
    ctx.quadraticCurveTo(W*.45,H*.45,pts[0][0],pts[0][1]);
    ctx.stroke();ctx.setLineDash([]);
    t+=16;
    if(!reduced)raf=requestAnimationFrame(draw);
  }
  draw();
  document.addEventListener("visibilitychange",function(){
    if(document.hidden){if(raf)cancelAnimationFrame(raf)}
    else if(!reduced){raf=requestAnimationFrame(draw)}
  });
})();

/* ================= DEMO DATA (labelled sample) ================= */
var SOURCES=[
  {id:"repo", name:"Open repositories", sub:"Source A", speed:900},
  {id:"portal",name:"Government portals",sub:"Source B", speed:1300},
  {id:"archive",name:"University archives",sub:"Source C", speed:1700},
  {id:"hub", name:"Community hubs",   sub:"Source D", speed:1100},
  {id:"legacy",name:"Legacy mirror",  sub:"Source E", speed:1500, fails:true}
];
var DATASETS=[
 {id:"tn-crop",title:"Tamil Nadu District Rainfall & Crop Yield, 2000–2024",rows:48200,cols:18,licence:"CC-BY",year:2024,missing:3.2,dup:0.4,docs:true,format:"CSV",
  keywords:["crop","yield","rainfall","tamil","nadu","district","monsoon","agriculture","predicting"],
  tasks:{regression:94,classification:62,forecasting:88,nlp:8}},
 {id:"global-crop",title:"Global Crop Production Statistics by Country",rows:196000,cols:24,licence:"CC0",year:2023,missing:6.8,dup:1.1,docs:true,format:"CSV",
  keywords:["crop","production","agriculture","yield","country","global","farming"],
  tasks:{regression:85,classification:55,forecasting:74,nlp:5}},
 {id:"soil",title:"Soil Health & Fertilizer Field Trials",rows:12400,cols:31,licence:"ODbL",year:2022,missing:11.4,dup:0.2,docs:false,format:"XLSX",
  keywords:["soil","fertilizer","crop","field","agriculture","nutrient"],
  tasks:{regression:78,classification:70,forecasting:40,nlp:4}},
 {id:"fakenews",title:"Fake News Corpus — Labelled Articles & Sources",rows:44898,cols:9,licence:"Research-only",year:2021,missing:1.9,dup:2.6,docs:true,format:"CSV",
  keywords:["fake","news","detecting","articles","misinformation","social","media","posts","text"],
  tasks:{regression:20,classification:93,forecasting:12,nlp:96}},
 {id:"rumour",title:"Social Media Rumour Threads with Veracity Labels",rows:6120,cols:14,licence:"CC-BY",year:2023,missing:8.1,dup:0.8,docs:true,format:"JSON",
  keywords:["social","media","rumour","posts","fake","news","threads","detecting"],
  tasks:{regression:15,classification:88,forecasting:18,nlp:91}},
 {id:"reviews",title:"E-commerce Product Reviews with Sentiment Scores",rows:568454,cols:10,licence:"CC0",year:2020,missing:0.7,dup:3.9,docs:true,format:"CSV",
  keywords:["reviews","sentiment","text","product","social","opinion"],
  tasks:{regression:44,classification:82,forecasting:10,nlp:89}},
 {id:"readmit",title:"Hospital Readmissions — Anonymised Admissions",rows:101766,cols:50,licence:"Research-only",year:2019,missing:14.6,dup:0.1,docs:true,format:"CSV",
  keywords:["hospital","readmissions","patients","admissions","forecasting","clinical","discharge"],
  tasks:{regression:66,classification:91,forecasting:72,nlp:6}},
 {id:"diabetes",title:"Diabetes Patient Outcomes Registry",rows:253680,cols:22,licence:"CC-BY",year:2022,missing:4.4,dup:0.3,docs:true,format:"CSV",
  keywords:["diabetes","patients","hospital","outcomes","clinical","health"],
  tasks:{regression:71,classification:89,forecasting:48,nlp:5}},
 {id:"traffic",title:"Urban Traffic Flow — Loop Sensor Counts",rows:1240000,cols:12,licence:"ODbL",year:2024,missing:2.3,dup:0.05,docs:false,format:"Parquet",qualityUnknown:true,
  keywords:["traffic","urban","sensor","flow","forecasting","city","vehicles"],
  tasks:{regression:80,classification:48,forecasting:95,nlp:3}},
 {id:"air",title:"Air Quality PM2.5 — City Monitor Readings",rows:876000,cols:16,licence:"CC-BY",year:2024,missing:5.5,dup:0.2,docs:true,format:"CSV",
  keywords:["air","quality","pollution","city","forecasting","pm2","environment"],
  tasks:{regression:84,classification:58,forecasting:93,nlp:4}}
];
/* raw arrivals: duplicates included on purpose so dedup has something to merge */
var ARRIVALS=[
 {id:"global-crop",src:"repo"},{id:"tn-crop",src:"portal"},{id:"fakenews",src:"hub"},
 {id:"tn-crop",src:"repo",dupTitle:"TN Rainfall–Yield Panel (mirror copy)"},
 {id:"soil",src:"archive"},{id:"readmit",src:"archive"},{id:"rumour",src:"hub"},
 {id:"diabetes",src:"portal"},{id:"traffic",src:"portal"},{id:"air",src:"repo"},
 {id:"reviews",src:"hub"},
 {id:"fakenews",src:"repo",dupTitle:"Fake News Dataset (re-upload)"}
];
var PRESETS=[
 {title:"Predicting crop yield from rainfall in Tamil Nadu",task:"regression",
  gap:"No sample dataset covers district-level soil moisture for 2020–2024 — the closest match pairs rainfall with yield but leaves soil out. That empty patch on the map is a research gap, not a failed search."},
 {title:"Detecting fake news in social media posts",task:"nlp",
  gap:"Nothing in the sample catalogue labels short-form video captions — text posts are covered, video misinformation is the gap."},
 {title:"Forecasting hospital readmissions after discharge",task:"classification",
  gap:"No sample dataset links readmissions to post-discharge follow-up visits; admissions data stops at the hospital door."},
 {title:"Forecasting urban traffic flow and air quality",task:"forecasting",
  gap:"Traffic and air quality exist separately in the sample catalogue — no joined dataset aligns sensor counts with PM2.5 by street segment."}
];
var TASKS=[
 {id:"classification",label:"Classification"},{id:"regression",label:"Regression"},
 {id:"forecasting",label:"Forecasting"},{id:"nlp",label:"NLP / text"}
];
var PARTS=[
 {id:"relevance",label:"Relevance"},{id:"task",label:"Task fit"},
 {id:"quality",label:"Quality"},{id:"suitability",label:"Suitability"}
];
var STOP={the:1,a:1,an:1,of:1,from:1,in:1,on:1,for:1,with:1,and:1,to:1,using:1,based:1,after:1};

var state={task:"regression",weights:{relevance:25,task:25,quality:25,suitability:25},
           ranked:[],compare:{},running:false,preset:0};

/* ---------- build controls ---------- */
var chipsBox=$("#presetChips");
PRESETS.forEach(function(p,i){
  var b=el("button","chip"+(i===0?" on":""),esc(p.title));b.type="button";
  b.addEventListener("click",function(){
    state.preset=i;
    chipsBox.querySelectorAll(".chip").forEach(function(c){c.classList.remove("on")});
    b.classList.add("on");
    $("#titleInput").value=p.title;
    setTask(p.task);
    runSearch();
  });
  chipsBox.appendChild(b);
});
var segBox=$("#taskSeg");
TASKS.forEach(function(t){
  var b=el("button",t.id===state.task?"on":"",t.label);b.type="button";b.dataset.task=t.id;
  b.addEventListener("click",function(){setTask(t.id);if(state.ranked.length&&!state.running)scoreAndRender(false)});
  segBox.appendChild(b);
});
function setTask(id){
  state.task=id;
  segBox.querySelectorAll("button").forEach(function(b){b.classList.toggle("on",b.dataset.task===id)});
}
var wGrid=$("#weightGrid");
PARTS.forEach(function(p){
  var wrap=el("div","weight");
  wrap.innerHTML='<label for="w-'+p.id+'">'+p.label+' <output id="wo-'+p.id+'">25</output></label>'+
    '<input type="range" id="w-'+p.id+'" min="0" max="100" value="25" aria-label="'+p.label+' weight">';
  wGrid.appendChild(wrap);
  wrap.querySelector("input").addEventListener("input",function(e){
    state.weights[p.id]=+e.target.value;
    $("#wo-"+p.id).textContent=e.target.value;
    if(state.ranked.length&&!state.running)scoreAndRender(false);
  });
});

/* ---------- scoring (real, computed) ---------- */
function tokens(text){
  return text.toLowerCase().replace(/[^a-z0-9\s]/g," ").split(/\s+/)
    .filter(function(w){return w.length>2&&!STOP[w]});
}
function scoreDataset(ds,queryTokens){
  var matched=ds.keywords.filter(function(k){return queryTokens.indexOf(k)>-1});
  var relevance=matched.length===0
    ? 14+(ds.id.length*7)%12
    : Math.min(98,Math.round(38+58*(matched.length/Math.max(3,queryTokens.length))));
  var task=ds.tasks[state.task];
  var quality=ds.qualityUnknown?null:
    Math.max(8,Math.round(100-ds.missing*1.7-ds.dup*2.2-(ds.docs?0:13)));
  var licScore={"CC0":38,"CC-BY":35,"ODbL":30,"Research-only":15}[ds.licence]||10;
  var recency=ds.year>=2023?32:ds.year>=2020?26:ds.year>=2016?18:10;
  var sizeScore=Math.min(30,Math.round(Math.log10(ds.rows)*6));
  var suitability=Math.min(98,licScore+recency+sizeScore);
  var parts={relevance:relevance,task:task,quality:quality,suitability:suitability};
  var num=0,den=0;
  PARTS.forEach(function(p){
    if(parts[p.id]==null)return;               /* missing ≠ low: excluded, not zero */
    num+=parts[p.id]*state.weights[p.id];den+=state.weights[p.id];
  });
  var total=den?Math.round(num/den):0;
  var taskLabel=TASKS.filter(function(t){return t.id===state.task})[0].label.toLowerCase();
  var evidence=[
    "<b>Relevance "+relevance+"</b> — "+(matched.length?("title terms matched: "+matched.join(", ")):"no title terms matched; kept only as a long shot")+".",
    "<b>Task fit "+task+"</b> — "+(task>=85?"labelled target ready for "+taskLabel:task>=60?"usable for "+taskLabel+" with feature work":"weak fit for "+taskLabel)+".",
    quality==null
      ? "<b>Quality — no evidence.</b> The source publishes no completeness metadata, so this part is left out of the total instead of scored as zero."
      : "<b>Quality "+quality+"</b> — "+ds.missing+"% missing cells, "+ds.dup+"% duplicate rows, "+(ds.docs?"documented schema":"no data dictionary")+".",
    "<b>Suitability "+suitability+"</b> — "+fmt(ds.rows)+" rows, "+ds.licence+" licence, updated "+ds.year+"."
  ];
  return {ds:ds,parts:parts,total:total,evidence:evidence,matched:matched};
}
function byId(id){return DATASETS.filter(function(d){return d.id===id})[0]}
function srcName(id){return SOURCES.filter(function(s){return s.id===id})[0].name}

/* ---------- search choreography ---------- */
var stepEls=document.querySelectorAll("#steps .step");
function setStep(n){
  stepEls.forEach(function(s,i){
    s.classList.toggle("active",i===n);
    s.classList.toggle("done",i<n||n===99);
  });
}
function renderSources(){
  var box=$("#sources");box.innerHTML="";
  SOURCES.forEach(function(s){
    var row=el("div","source");row.id="src-"+s.id;
    row.innerHTML='<div class="sname">'+esc(s.name)+'<span>'+esc(s.sub)+'</span></div>'+
      '<div class="track"><i></i></div><div class="sstatus">waiting</div>';
    box.appendChild(row);
  });
}
function wait(ms){return new Promise(function(r){setTimeout(r,reduced?Math.min(ms,60):ms)})}

function understoodHTML(title){
  var toks=tokens(title);
  var highlighted=esc(title).replace(/[A-Za-z]{3,}/g,function(w){
    return toks.indexOf(w.toLowerCase())>-1?"<b>"+w+"</b>":w;
  });
  var taskLabel=TASKS.filter(function(t){return t.id===state.task})[0].label;
  return '<span class="mono">Understood as — correct anything that looks wrong</span>'+
    highlighted+'<br><span style="color:var(--ink-soft)">Task: <b style="background:none">'+taskLabel+'</b> · Key terms: '+
    (toks.length?toks.join(", "):"none found — try adding subject words")+'</span>';
}

async function runSearch(){
  if(state.running){state.pending=true;return} /* queue, never drop the click */
  var title=$("#titleInput").value.trim();
  if(!title){$("#titleInput").focus();return}
  state.running=true;
  var btn=$("#runBtn");btn.disabled=true;btn.textContent="Searching…";
  state.compare={};renderCompare();
  $("#gapNote").classList.remove("show");

  /* step 1 — understand */
  setStep(0);
  var u=$("#understood");u.innerHTML=understoodHTML(title);u.classList.add("show");
  renderSources();
  var results=$("#results");results.innerHTML="";
  $("#resultsNote").textContent="Understanding the title…";
  await wait(650);

  /* step 2 — parallel sources, cards stream in */
  setStep(1);
  $("#resultsNote").textContent="Searching "+SOURCES.length+" sources in parallel…";
  var arrivalsBySrc={};
  ARRIVALS.forEach(function(a){(arrivalsBySrc[a.src]=arrivalsBySrc[a.src]||[]).push(a)});
  var cardEls={}; /* arrival index -> element */
  var jobs=SOURCES.map(async function(s){
    var row=$("#src-"+s.id),bar=row.querySelector(".track i"),status=row.querySelector(".sstatus");
    status.textContent="searching…";
    var stepsN=10;
    for(var i=1;i<=stepsN;i++){
      bar.style.width=(i/stepsN*100)+"%";
      if(s.fails&&i===6){
        row.classList.add("fail");
        status.textContent="timed out — skipped";
        return; /* fault-isolated: the rest carry on */
      }
      await wait(s.speed/stepsN);
      if(!s.fails&&arrivalsBySrc[s.id]){
        var due=arrivalsBySrc[s.id].filter(function(a,idx){return Math.floor((idx+1)/(arrivalsBySrc[s.id].length+1)*stepsN)===i});
        due.forEach(function(a){
          var idx=ARRIVALS.indexOf(a);
          var card=arrivalCard(a);
          results.appendChild(card);cardEls[idx]=card;
          requestAnimationFrame(function(){card.classList.add("in")});
        });
      }
    }
    status.textContent=(arrivalsBySrc[s.id]?arrivalsBySrc[s.id].length:0)+" found";
  });
  await Promise.all(jobs);
  $("#resultsNote").textContent=ARRIVALS.length+" raw results in. One source timed out — the search carried on without it.";
  await wait(700);

  /* step 3 — dedup merge */
  setStep(2);
  var dupCount=0;
  ARRIVALS.forEach(function(a,idx){
    if(a.dupTitle&&cardEls[idx]){
      dupCount++;
      cardEls[idx].classList.add("merging");
      setTimeout(function(){if(cardEls[idx].parentNode)cardEls[idx].parentNode.removeChild(cardEls[idx])},reduced?60:520);
    }
  });
  /* tag canonical cards that absorbed a duplicate */
  var mergedIds={};
  ARRIVALS.forEach(function(a){if(a.dupTitle)mergedIds[a.id]=(mergedIds[a.id]||1)+1});
  ARRIVALS.forEach(function(a,idx){
    if(!a.dupTitle&&mergedIds[a.id]&&cardEls[idx]){
      var badges=cardEls[idx].querySelector(".badges");
      if(badges&&!badges.querySelector(".merged"))
        badges.appendChild(el("span","badge merged","Merged ×"+mergedIds[a.id]+" sources"));
    }
  });
  state.mergedIds=mergedIds;
  $("#resultsNote").textContent="Deduplicated: "+dupCount+" duplicate copies merged into their originals. Versions stay separate — only true copies merge.";
  await wait(950);

  /* step 4 — score & rank */
  setStep(3);
  scoreAndRender(true,title);
  await wait(500);
  setStep(99);
  var gap=PRESETS[state.preset]&&PRESETS[state.preset].title===title?PRESETS[state.preset].gap:null;
  if(gap){
    var g=$("#gapNote");
    g.innerHTML='<span class="mono">Research gap spotted</span>'+esc(gap);
    g.classList.add("show");
  }
  btn.disabled=false;btn.textContent="Search →";
  state.running=false;
  if(state.pending){state.pending=false;runSearch()}
}

function arrivalCard(a){
  var ds=byId(a.id);
  var card=el("article","card"+(a.dupTitle?" dup":""));
  card.innerHTML=
    '<div class="card-top"><div class="rank">·<small>arriving</small></div>'+
    '<div><h5>'+esc(a.dupTitle||ds.title)+'</h5>'+
    '<div class="card-meta">'+fmt(ds.rows)+' rows · '+ds.cols+' cols · '+ds.format+' · '+ds.year+'</div>'+
    '<div class="badges"><span class="badge">via '+esc(srcName(a.src))+'</span>'+
    (a.dupTitle?'<span class="badge merged">duplicate?</span>':'')+
    '<span class="badge lic">'+esc(ds.licence)+'</span></div></div></div>';
  return card;
}

function scoreAndRender(animate,titleOverride){
  var title=(titleOverride||$("#titleInput").value).trim();
  var toks=tokens(title);
  var seen={},canonical=[];
  ARRIVALS.forEach(function(a){if(!seen[a.id]){seen[a.id]=1;canonical.push(byId(a.id))}});
  var scored=canonical.map(function(ds){return scoreDataset(ds,toks)});
  scored.sort(function(x,y){return y.total-x.total});
  state.ranked=scored;
  var shown=scored.slice(0,8);
  var results=$("#results");results.innerHTML="";
  shown.forEach(function(r,i){results.appendChild(rankedCard(r,i+1,animate))});
  $("#resultsNote").textContent="Ranked "+scored.length+" unique datasets · showing top "+shown.length+
    " · weights R"+state.weights.relevance+" / T"+state.weights.task+" / Q"+state.weights.quality+" / S"+state.weights.suitability;
  renderCompare();
  renderCode();
}

function rankedCard(r,rank,animate){
  var ds=r.ds;
  var card=el("article","card");
  var bars=PARTS.map(function(p){
    var v=r.parts[p.id];
    if(v==null)
      return '<div class="bar-row missing"><span class="bl">'+p.label+'</span><div class="bar-track"></div><span class="bv">no evidence</span></div>';
    return '<div class="bar-row"><span class="bl">'+p.label+'</span><div class="bar-track"><i data-w="'+v+'"></i></div><span class="bv">'+v+'</span></div>';
  }).join("");
  var merged=state.mergedIds&&state.mergedIds[ds.id];
  card.innerHTML=
    '<div class="card-top"><div class="rank">'+rank+'<small>rank</small></div>'+
    '<div><h5>'+esc(ds.title)+'</h5>'+
    '<div class="card-meta">'+fmt(ds.rows)+' rows · '+ds.cols+' cols · '+ds.format+' · updated '+ds.year+'</div>'+
    '<div class="badges">'+(merged?'<span class="badge merged">Merged ×'+merged+' sources</span>':'')+
    '<span class="badge lic">'+esc(ds.licence)+'</span>'+
    '<span class="badge">'+ds.missing+'% missing</span></div></div>'+
    '<div class="total"><div class="num">'+r.total+'</div><small>score / 100</small></div></div>'+
    '<div class="bars">'+bars+'</div>'+
    '<div class="evidence"><ul>'+r.evidence.map(function(e){return "<li>"+e+"</li>"}).join("")+'</ul></div>'+
    '<div class="card-actions">'+
      '<button type="button" class="mini-btn ev-btn" aria-expanded="false">Why this score?</button>'+
      '<button type="button" class="mini-btn cmp-btn'+(state.compare[ds.id]?" on":"")+'">'+
        (state.compare[ds.id]?"✓ In compare":"+ Compare")+'</button>'+
    '</div>';
  card.querySelector(".ev-btn").addEventListener("click",function(){
    var ev=card.querySelector(".evidence"),open=ev.classList.toggle("show");
    this.setAttribute("aria-expanded",open);
    this.textContent=open?"Hide evidence":"Why this score?";
  });
  card.querySelector(".cmp-btn").addEventListener("click",function(){
    if(state.compare[ds.id]){delete state.compare[ds.id]}
    else{
      if(Object.keys(state.compare).length>=5){
        $("#compareSub").textContent="Compare holds 5 at most — remove one to add another.";
        $("#compareBox").classList.add("show");
        $("#compareBox").scrollIntoView({behavior:reduced?"auto":"smooth",block:"nearest"});
        return;
      }
      state.compare[ds.id]=true;
    }
    this.classList.toggle("on",!!state.compare[ds.id]);
    this.textContent=state.compare[ds.id]?"✓ In compare":"+ Compare";
    renderCompare();
  });
  requestAnimationFrame(function(){
    card.classList.add("in");
    card.querySelectorAll(".bar-track i").forEach(function(bar){
      bar.style.width=bar.dataset.w+"%";
    });
  });
  return card;
}

/* ---------- compare ---------- */
function renderCompare(){
  var ids=Object.keys(state.compare);
  var box=$("#compareBox"),grid=$("#compareGrid");
  if(!ids.length){box.classList.remove("show");grid.innerHTML="";return}
  box.classList.add("show");
  $("#compareSub").textContent="Comparing "+ids.length+" of up to 5 datasets. Best value in each row is marked in gold.";
  var rows=ids.map(function(id){
    return state.ranked.filter(function(r){return r.ds.id===id})[0];
  }).filter(Boolean);
  function best(key,lower){
    var vals=rows.map(function(r){return key==="total"?r.total:key==="rows"?r.ds.rows:key==="missing"?r.ds.missing:r.parts[key]})
      .filter(function(v){return v!=null});
    return lower?Math.min.apply(null,vals):Math.max.apply(null,vals);
  }
  var defs=[
    ["Total","total",false,function(r){return r.total}],
    ["Relevance","relevance",false,function(r){return r.parts.relevance}],
    ["Task fit","task",false,function(r){return r.parts.task}],
    ["Quality","quality",false,function(r){return r.parts.quality==null?"no evidence":r.parts.quality}],
    ["Suitability","suitability",false,function(r){return r.parts.suitability}],
    ["Rows","rows",false,function(r){return fmt(r.ds.rows)}],
    ["Missing","missing",true,function(r){return r.ds.missing+"%"}],
    ["Licence",null,false,function(r){return r.ds.licence}],
    ["Updated",null,false,function(r){return r.ds.year}]
  ];
  grid.innerHTML="";
  rows.forEach(function(r){
    var card=el("div","cmp-card");
    card.innerHTML="<h5>"+esc(r.ds.title)+"</h5>"+defs.map(function(d){
      var raw=d[1]==="total"?r.total:d[1]==="rows"?r.ds.rows:d[1]==="missing"?r.ds.missing:d[1]?r.parts[d[1]]:null;
      var isBest=d[1]&&raw!=null&&raw===best(d[1],d[2])&&rows.length>1;
      return '<div class="cmp-row"><span>'+d[0]+'</span><b class="'+(isBest?"best":"")+'">'+esc(String(d[3](r)))+(isBest?" ★":"")+"</b></div>";
    }).join("");
    grid.appendChild(card);
  });
}

$("#runBtn").addEventListener("click",runSearch);
$("#titleInput").addEventListener("keydown",function(e){if(e.key==="Enter")runSearch()});
$("#titleInput").addEventListener("input",function(){
  chipsBox.querySelectorAll(".chip").forEach(function(c){c.classList.remove("on")});
});

/* ================= FEATURES ================= */
var FEATURES=[
 ["Start from anything","A <b>title</b>, a paragraph of <b>description</b>, or the <b>PDF / DOCX</b> of your proposal. DataFindr extracts the subject, task and key terms — then shows you what it understood, so you can <b>correct it</b> before a single source is searched.",["Title","Description","PDF","DOCX","Correctable"]],
 ["Parallel, fault-isolated search","Every source is queried <b>at the same time</b>, not one after another. If a source times out or errors, it is marked and skipped — <b>one dead source never kills the search</b>, exactly as the Legacy mirror did in the demo above.",["Parallel","Timeouts isolated","Partial results kept"]],
 ["Dedup without merging versions","The same dataset re-uploaded under three names becomes <b>one record</b> with its sources listed. But a 2023 edition and a 2024 edition are <b>versions, not duplicates</b> — they stay separate, because training on the wrong vintage is its own bug.",["Copies merged","Versions preserved","Provenance kept"]],
 ["Scores that explain themselves","Four parts — <b>relevance, task fit, quality, suitability</b> — each with the evidence behind the number. And when evidence is missing, that part is <b>excluded from the total, not scored as zero</b>. Missing is not low.",["Relevance","Task fit","Quality","Suitability","Missing ≠ low"]],
 ["Research gaps, named","When nothing covers part of your title, DataFindr says so plainly instead of padding the list with near-misses. The <b>empty patch on the map</b> is often the most useful result — it is where your contribution can live.",["Coverage check","Gap report"]],
 ["File inspection","Before you commit, the file itself is opened: <b>rows, columns, missing values, duplicate rows</b>, types and ranges. A beautiful title match with 40% missing target column stops being beautiful very quickly.",["Rows & columns","Missing","Duplicates"]],
 ["Hidden-problem hunt","The quiet saboteurs get flagged by name: <b><span class='mono'>?</span> placeholders</b>, <b><span class='mono'>-999</span> sentinels</b> pretending to be measurements, <b>decimal commas</b> breaking parsers, and <b>leakage columns</b> that secretly contain the answer. Try the inspection lab below.",["? placeholders","-999 sentinels","Decimal commas","Leakage"]],
 ["Starter notebook","Pick a dataset and get a <b>ready-to-run notebook</b>: load, inspect, clean the flagged problems, split, and a first baseline — so the first hour goes to modelling, not plumbing.",["Load & clean","Baseline included"]],
 ["Compare up to five","Shortlist <b>up to 5 datasets</b> and read them side by side — every score part, size, missingness, licence and recency, with the best value in each row marked. Decisions get easier when the trade-offs share a screen.",["Up to 5","Best-in-row marked"]],
 ["BibTeX + load code","Every dataset carries a <b>BibTeX entry</b> for your report and <b>copy-paste load code</b> for your script. Citing your data stops being the thing you remember at 2 a.m. before submission.",["BibTeX","pandas / polars"]],
 ["Exports that travel","The whole shortlist — ranking, scores, evidence, licences — exports as <b>Markdown</b> for reports, <b>CSV</b> for spreadsheets and <b>JSON</b> for scripts. The buttons below generate real files from this page's ranking.",["Markdown","CSV","JSON"]]
];
var rowsBox=$("#featureRows");
FEATURES.forEach(function(f,i){
  var item=el("div","row-item");
  var num=("0"+(i+1)).slice(-2);
  item.innerHTML=
    '<button type="button" class="row-btn" aria-expanded="false">'+
      '<span class="idx">'+num+'</span><span class="rt">'+esc(f[0])+'</span><span class="plus" aria-hidden="true">+</span></button>'+
    '<div class="row-panel"><div class="row-panel-inner"><span></span><div><p>'+f[1]+'</p>'+
      '<div class="tags">'+f[2].map(function(t){return '<span class="badge">'+esc(t)+"</span>"}).join("")+"</div>"+
    "</div></div></div>";
  var btn=item.querySelector(".row-btn"),panel=item.querySelector(".row-panel");
  btn.addEventListener("click",function(){
    var open=item.classList.toggle("open");
    btn.setAttribute("aria-expanded",open);
    panel.style.maxHeight=open?panel.scrollHeight+"px":"0";
  });
  rowsBox.appendChild(item);
});

/* ================= INSPECTION LAB ================= */
var SAMPLE_CSV=[
 "patient_id,age,bmi,glucose,readmitted,readmitted_copy",
 "P-101,54,27.4,142,0,0",
 "P-102,?,31.2,-999,1,1",
 "P-103,67,\"29,8\",168,1,1",
 "P-104,45,24.1,?,0,0",
 "P-105,72,33.6,190,1,1",
 "P-105,72,33.6,190,1,1",
 "P-106,59,-999,155,0,0",
 "P-107,63,28.9,\"7,4\",?,?"
].join("\n");
function parseCSV(text){
  return text.split("\n").map(function(line){
    var out=[],cur="",q=false;
    for(var i=0;i<line.length;i++){
      var c=line[i];
      if(c==='"')q=!q;
      else if(c===","&&!q){out.push(cur);cur=""}
      else cur+=c;
    }
    out.push(cur);return out;
  });
}
var inspected=false,cleaned=false;
function renderSample(){
  var rows=parseCSV(SAMPLE_CSV),head=rows[0],body=rows.slice(1);
  if(cleaned){
    var seen={},out=[];
    body.forEach(function(r){
      var key=r.join("|");if(seen[key])return;seen[key]=1;
      out.push(r.slice(0,5).map(function(c){
        if(c==="?"||c==="-999")return "—";
        if(/^\d+,\d+$/.test(c))return c.replace(",",".");
        return c;
      }));
    });
    body=out;head=head.slice(0,5);
  }
  var html='<table class="sample"><thead><tr>'+head.map(function(h){
    return '<th class="'+(h.indexOf("_copy")>-1?"leak":"")+'">'+esc(h)+"</th>"}).join("")+"</tr></thead><tbody>";
  body.forEach(function(r){
    html+="<tr>"+r.map(function(c){
      var cls="";
      if(!cleaned&&(c==="?"||c==="-999"||/^\d+,\d+$/.test(c)))cls="bad";
      if(cleaned&&(c==="—"||/^\d+\.\d$/.test(c)))cls="fixed";
      return '<td class="'+cls+'">'+esc(c)+"</td>";
    }).join("")+"</tr>";
  });
  html+="</tbody></table>";
  $("#sampleTable").innerHTML=html;
}
renderSample();
$("#inspectBtn").addEventListener("click",function(){
  var rows=parseCSV(SAMPLE_CSV),head=rows[0],body=rows.slice(1);
  var missing=0,sentinels=0,decCommas=0,seen={},dupes=0;
  body.forEach(function(r){
    var key=r.join("|");if(seen[key])dupes++;seen[key]=1;
    r.forEach(function(c){
      if(c==="?"||c==="")missing++;
      if(c==="-999")sentinels++;
      if(/^\d+,\d+$/.test(c))decCommas++;
    });
  });
  var stats=[[body.length,"Rows"],[head.length,"Columns"],[missing+sentinels,"Missing / sentinel cells"],[dupes,"Duplicate rows"]];
  $("#inspectStats").innerHTML=stats.map(function(s){
    return '<div class="stat-box"><div class="v">'+s[0]+'</div><div class="k">'+s[1]+"</div></div>";
  }).join("");
  var flags=[
    ["?","<b>"+missing+" placeholder cells</b> use <span class='mono'>?</span> instead of a real missing marker — most parsers read them as text and poison the column type."],
    ["-999","<b>"+sentinels+" sentinel values</b> of -999 sit inside numeric columns. Averaged naively, one -999 glucose reading drags the mean off a cliff."],
    ["1,5","<b>"+decCommas+" decimal commas</b> (29,8 · 7,4) will split into two fields or parse as strings depending on the loader."],
    ["LEAK","<b>readmitted_copy</b> duplicates the target column exactly. Train on it and your model scores 100% — until it meets real data. Classic leakage."],
    ["DUP","<b>"+dupes+" exact duplicate row</b> (P-105 twice) quietly double-weights one patient in every metric."]
  ];
  $("#inspectFlags").innerHTML=flags.map(function(f){
    return '<div class="flag"><code>'+f[0]+"</code><div>"+f[1]+"</div></div>";
  }).join("");
  $("#labNote").textContent="Inspection complete — computed from the sample file above. Five problem types, all invisible from the dataset title.";
  $("#cleanBtn").disabled=false;
  inspected=true;
});
$("#cleanBtn").addEventListener("click",function(){
  cleaned=!cleaned;
  renderSample();
  this.textContent=cleaned?"Show original":"Preview cleaned";
  $("#labNote").textContent=cleaned
    ?"Cleaned preview: placeholders and sentinels become explicit missing (—), decimal commas become points, the duplicate row and the leakage column are dropped. The starter notebook applies exactly this."
    :"Original file, problems highlighted. Toggle the cleaned preview to see the fix.";
});

/* ================= CODE + EXPORT ================= */
var codeTab="load";
function slug(s){return s.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")}
function topDataset(){return state.ranked.length?state.ranked[0]:null}
function codeFor(tab){
  var top=topDataset();
  if(!top)return "# Run the expedition above first —\n# the top-ranked dataset generates its code here.";
  var ds=top.ds,s=slug(ds.title);
  if(tab==="load")
    return "# "+ds.title+"\n# Score "+top.total+"/100 · "+ds.licence+" · sample catalogue entry\n"+
      "import pandas as pd\n\n"+
      'df = pd.read_csv("data/'+s+'.csv")\n'+
      "print(df.shape)        # ("+fmt(ds.rows)+", "+ds.cols+") expected\n"+
      "print(df.isna().mean())  # check the "+ds.missing+"% missing claim";
  if(tab==="notebook")
    return "# Starter notebook — "+ds.title+"\n"+
      "1. Load & shape check      ("+fmt(ds.rows)+" rows × "+ds.cols+" cols)\n"+
      "2. Inspect flagged cells   (?, -999, decimal commas)\n"+
      "3. Clean & type-fix        (explicit missing, numeric casts)\n"+
      "4. Leakage sweep           (drop target copies)\n"+
      "5. Train / validation split\n"+
      "6. First baseline          ("+state.task+")\n"+
      "7. Score vs. the shortlist runners-up";
  return "@dataset{"+s.replace(/-/g,"_")+",\n"+
    "  title        = {"+ds.title+"},\n"+
    "  year         = {"+ds.year+"},\n"+
    "  licence      = {"+ds.licence+"},\n"+
    "  note         = {Ranked "+top.total+"/100 by DataFindr;\n"+
    "                  relevance "+top.parts.relevance+", task fit "+top.parts.task+
    (top.parts.quality==null?", quality: no evidence":", quality "+top.parts.quality)+
    ", suitability "+top.parts.suitability+"}\n}";
}
function renderCode(){$("#codeOut").textContent=codeFor(codeTab)}
document.querySelectorAll("#codeTabs button").forEach(function(b){
  b.addEventListener("click",function(){
    document.querySelectorAll("#codeTabs button").forEach(function(x){x.classList.remove("on")});
    b.classList.add("on");codeTab=b.dataset.tab;renderCode();
  });
});
renderCode();
$("#copyBtn").addEventListener("click",function(){
  var text=codeFor(codeTab),toast=$("#copyToast");
  function done(){toast.textContent="Copied — paste it where it belongs."}
  if(navigator.clipboard&&navigator.clipboard.writeText)
    navigator.clipboard.writeText(text).then(done,function(){fallback()});
  else fallback();
  function fallback(){
    var ta=document.createElement("textarea");ta.value=text;document.body.appendChild(ta);
    ta.select();try{document.execCommand("copy");done()}catch(e){toast.textContent="Copy blocked — select the text manually."}
    document.body.removeChild(ta);
  }
});
document.querySelectorAll("[data-export]").forEach(function(b){
  b.addEventListener("click",function(){
    var kind=b.dataset.export,toast=$("#exportToast");
    if(!state.ranked.length){toast.textContent="Run the expedition first — there is no shortlist yet.";return}
    var title=$("#titleInput").value.trim(),content="",mime="text/plain";
    if(kind==="json"){
      mime="application/json";
      content=JSON.stringify({project:title,task:state.task,weights:state.weights,
        note:"Sample catalogue demo",
        datasets:state.ranked.map(function(r,i){return{rank:i+1,title:r.ds.title,total:r.total,
          parts:r.parts,rows:r.ds.rows,columns:r.ds.cols,licence:r.ds.licence,year:r.ds.year,
          missing_pct:r.ds.missing}})},null,2);
    }else if(kind==="csv"){
      mime="text/csv";
      content="rank,title,total,relevance,task_fit,quality,suitability,rows,columns,licence,year,missing_pct\n"+
        state.ranked.map(function(r,i){
          return [i+1,'"'+r.ds.title.replace(/"/g,'""')+'"',r.total,r.parts.relevance,r.parts.task,
            r.parts.quality==null?"":r.parts.quality,r.parts.suitability,r.ds.rows,r.ds.cols,
            r.ds.licence,r.ds.year,r.ds.missing].join(",");
        }).join("\n");
    }else{
      mime="text/markdown";
      content="# Dataset shortlist — "+title+"\n\nTask: "+state.task+
        " · Weights: relevance "+state.weights.relevance+", task fit "+state.weights.task+
        ", quality "+state.weights.quality+", suitability "+state.weights.suitability+
        "\n\n| Rank | Dataset | Score | Relevance | Task fit | Quality | Suitability | Rows | Licence |\n"+
        "|---|---|---|---|---|---|---|---|---|\n"+
        state.ranked.map(function(r,i){
          return "| "+(i+1)+" | "+r.ds.title+" | "+r.total+" | "+r.parts.relevance+" | "+r.parts.task+
            " | "+(r.parts.quality==null?"no evidence":r.parts.quality)+" | "+r.parts.suitability+
            " | "+fmt(r.ds.rows)+" | "+r.ds.licence+" |";
        }).join("\n")+"\n\n_Generated by DataFindr from a labelled sample catalogue. Missing evidence is excluded from totals, never scored as zero._\n";
    }
    var blob=new Blob([content],{type:mime});
    var a=document.createElement("a");
    a.href=URL.createObjectURL(blob);
    a.download="datafindr-shortlist."+kind;
    document.body.appendChild(a);a.click();document.body.removeChild(a);
    setTimeout(function(){URL.revokeObjectURL(a.href)},2000);
    toast.textContent="Downloaded datafindr-shortlist."+kind+" — "+state.ranked.length+" datasets, current weights applied.";
  });
});

/* auto-run once so the shortlist is alive on arrival */
setTimeout(runSearch,reduced?100:700);
})();
