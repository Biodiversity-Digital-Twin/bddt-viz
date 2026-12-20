// Analysis tools for the viewer: compare, charts, scenarios, uncertainty and export.
// index.html builds the map and calls initAnalysis(D) once; D is its side of the contract (live
// getters and the functions used here). window.vizController exposes the results (IF-VF-05,
// docs/architecture/02-vis-fe-interfaces.md §7), and the Analysis panel uses the same calls.
//
// Numbers come from tiles the page already draws: "terrarium" rows (a row's `dem`) hold values,
// and a continuous GIBS layer's colours are read back through its published colormap, a bin at a
// time. Other layers (class maps, photographs, tracks) can be compared and exported, not charted.
import {encodeGif} from './gif.js';

const $=(h)=>{ const t=document.createElement('template'); t.innerHTML=h.trim(); return t.content.firstElementChild; };
const pool=async(items,n,fn)=>{ let i=0; const out=new Array(items.length);
  await Promise.all(Array.from({length:Math.min(n,items.length)},async()=>{ while(i<items.length){ const j=i++; out[j]=await fn(items[j],j); } })); return out; };

export function initAnalysis(D){
  const {esc,err,nameOf,active,stack}=D;
  const mapEl=document.getElementById('map'), panel=document.getElementById('anPanel'), body=document.getElementById('anBody');

  // ---------- values ----------
  const isDem=r=>!!(r&&r.xyz&&r.xyz.dem);
  const palOf=r=>r&&r.gibs&&!r.gibs.categorical&&D.palettes[r.gibs.palette]||null;
  const isGibsNum=r=>!!(palOf(r)&&palOf(r).bins);
  const numeric=r=>isDem(r)||isGibsNum(r);
  const yearsOf=r=>(isDem(r)&&r.xyz.years||[]).map(Number);
  const unitOf=r=>D.labelUnitFor(r).unit||'';
  const scenOf=id=>(D.row(id)||{}).scenario||null;
  // The layer's record whether or not it is on: charts read layers that are not drawn.
  const recOf=id=>active.get(id)||D.recordFor(id);
  const gibsCache=new Map();
  function gibsValues(url,pal){
    if(gibsCache.has(url)) return gibsCache.get(url);
    const p=(async()=>{
      for(let t=0;t<3;t++){          // GIBS sometimes answers with an off-palette render: ask again
        const res=await fetch(url+(t?`?czdt=${Date.now()}`:''));
        if(!res.ok) throw new Error('HTTP '+res.status);
        const bmp=await createImageBitmap(await res.blob(),{colorSpaceConversion:'none',premultiplyAlpha:'none'});
        const cv=new OffscreenCanvas(bmp.width,bmp.height), cx=cv.getContext('2d',{willReadFrequently:true});
        cx.drawImage(bmp,0,0);
        const img=cx.getImageData(0,0,bmp.width,bmp.height), px=img.data, e=new Float32Array(px.length/4).fill(NaN);
        let on=0, off=0;
        for(let i=0,j=0;i<px.length;i+=4,j++){
          if(!px[i+3]) continue; on++;
          const bin=pal.bins[`${px[i]},${px[i+1]},${px[i+2]}`]; if(!bin){ off++; continue; }
          e[j]=bin[0]==null?bin[1]:bin[1]==null?bin[0]:(bin[0]+bin[1])/2;
        }
        if(!on||off/on<0.02) return {W:bmp.width,H:bmp.height,e,img};
      }
      throw new Error('bad GIBS render');
    })();
    gibsCache.set(url,p); p.catch(()=>gibsCache.delete(url));
    while(gibsCache.size>40) gibsCache.delete(gibsCache.keys().next().value);
    return p;
  }
  // One tile of values, NaN where there is none. A missing tile is all NaN (null).
  async function valueTile(r,year,z,x,y){
    const fill=u=>u.replace('{z}',z).replace('{x}',x).replace('{y}',y);
    try{
      if(isGibsNum(r)) return await gibsValues(fill(D.gibsTileUrl(r,r.day||D.gibsDay(r))),palOf(r));
      const t=await D.demTile(fill(D.absTpl(D.xyzTileUrl(r,year))));
      if(r.xyz.dem.signed) return t;
      return {W:t.W,H:t.H,e:t.e.map(v=>v>0?v:NaN)};      // unsigned rows: 0 is "no data"
    }catch(_){ return null; }
  }
  const mercY=lat=>0.5-Math.log(Math.tan(Math.PI/4+lat*Math.PI/360))/(2*Math.PI);
  const latOf=y=>Math.atan(Math.sinh(Math.PI*(1-2*y)))*180/Math.PI;
  const ringsOf=g=>g.type==='Polygon'?g.coordinates:g.type==='MultiPolygon'?g.coordinates.flat():null;
  function inside(rings,x,y){
    let c=false;
    for(const R of rings) for(let i=0,j=R.length-1;i<R.length;j=i++){
      const [xi,yi]=R[i],[xj,yj]=R[j]; if((yi>y)!==(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi) c=!c; }
    return c;
  }
  // The values inside a Point or Polygon, weighted by ground area. Large areas are read from a
  // coarser zoom (about 300 px across), so a 119-year series stays a few hundred small tiles.
  async function sampleArea(r,year,g){
    const zmax=r.maxzoom??5;
    if(g.type==='Point'){
      const [lon,lat]=g.coordinates, n=2**zmax, X=(lon+180)/360*n, Y=mercY(lat)*n;
      const t=await valueTile(r,year,zmax,Math.floor(X),Math.floor(Y)); if(!t) return {v:[],w:[]};
      const v=t.e[Math.floor((Y%1)*t.H)*t.W+Math.floor((X%1)*t.W)];
      return v===v?{v:[v],w:[1]}:{v:[],w:[]};
    }
    const rings=ringsOf(g); if(!rings) throw err('bad_spec','A chart needs a Point, Polygon or MultiPolygon');
    const xs=rings.flat().map(p=>p[0]), ys=rings.flat().map(p=>p[1]);
    const w=Math.min(...xs), e=Math.max(...xs), s=Math.max(-85,Math.min(...ys)), nn=Math.min(85,Math.max(...ys));
    const span=Math.max((e-w)/360,mercY(s)-mercY(nn));
    const z=Math.max(0,Math.min(zmax,Math.floor(Math.log2(300/256/Math.max(span,1e-9))))), n=2**z, V=[], A=[], K=[], todo=[];
    for(let x=Math.floor((w+180)/360*n);x<=Math.floor((e+180)/360*n-1e-9);x++)
      for(let y=Math.floor(mercY(nn)*n);y<=Math.floor(mercY(s)*n-1e-9);y++) todo.push([x,y]);
    for(const [[x,y],t] of (await Promise.all(todo.map(async k=>[k,await valueTile(r,year,z,...k)])))){
      if(!t) continue;
      for(let j=0;j<t.H;j++){
        const lat=latOf((y+(j+.5)/t.H)/n); if(lat<s||lat>nn) continue;
        const a=Math.cos(lat*Math.PI/180)**2;
        for(let i=0;i<t.W;i++){
          const v=t.e[j*t.W+i]; if(v!==v) continue;
          const lon=(x+(i+.5)/t.W)/n*360-180;
          if(lon<w||lon>e||!inside(rings,lon,lat)) continue;
          V.push(v); A.push(a); K.push(`${z}/${x}/${y}/${j*t.W+i}`);
        }
      }
    }
    if(!V.length) return sampleArea(r,year,{type:'Point',coordinates:[(w+e)/2,(s+nn)/2]});   // smaller than a pixel
    return {v:V,w:A,k:K};
  }
  // Coverage can change between years (forest carbon blanks cells that fall to about zero), and an
  // average over whatever is left then jumps though no place changed. So samples that are compared
  // keep only the cells they all have. Returns the trimmed samples and whether any cell was dropped.
  function commonCells(S){
    const on=S.filter(s=>s.v.length); if(on.length<2||on.some(s=>!s.k)) return {S,cut:false};
    let keep=new Set(on[0].k); for(const s of on.slice(1)){ const h=new Set(s.k); keep=new Set([...keep].filter(k=>h.has(k))); }
    if(!keep.size||on.every(s=>s.k.length===keep.size)) return {S,cut:false};
    return {cut:true,S:S.map(s=>{ if(!s.v.length) return s; const i=s.k.map((k,j)=>keep.has(k)?j:-1).filter(j=>j>=0); return {v:i.map(j=>s.v[j]),w:i.map(j=>s.w[j])}; })};
  }
  function stats({v,w}){
    if(!v.length) return null;
    const o=v.map((_,i)=>i).sort((a,b)=>v[a]-v[b]), tot=w.reduce((a,b)=>a+b,0);
    const q=p=>{ let c=0; for(const i of o){ c+=w[i]; if(c>=p*tot) return v[i]; } return v[o[o.length-1]]; };
    return {mean:v.reduce((a,x,i)=>a+x*w[i],0)/tot, median:q(.5), min:v[o[0]], max:v[o[o.length-1]], p05:q(.05), p95:q(.95), n:v.length};
  }

  // ---------- compare ----------
  // swipe and side-by-side draw the right-hand layer in a second map laid over the first, its style
  // copied from the first; difference paints right − left on the first map. Spec: {mode, left,
  // right, rightYear?}. rightYear (an addition to the contract) pins the right side to a year of a
  // yearly layer, so one layer can be compared with itself; the left side follows the time bar.
  let cmp=null, cmpMap=null, cmpT=0, camLock=false;
  const wrap=$(`<div class="an-cmp" hidden><div class="an-cmp-map"></div></div>`);
  const bar=$(`<div class="an-div" hidden tabindex="0" role="slider" aria-label="Compare position" aria-valuemin="2" aria-valuemax="98"><i></i></div>`);
  const tagL=$('<div class="an-tag l" hidden></div>'), tagR=$('<div class="an-tag r" hidden></div>');
  let pos=50;
  const lidsOf=r=>r.trk?D.trkLayerIds(r):[r.lyrId,r.lyrId+'-ln'];
  const showOn=(m,r,on)=>{ for(const l of lidsOf(r)) if(m.getLayer(l)) m.setLayoutProperty(l,'visibility',on?'visible':'none'); };
  const rasterOf=(r,year)=>({src:{type:'raster',tiles:[D.xyzSrcUrl(r,year)],tileSize:r.xyz.tile_size||256,maxzoom:r.maxzoom,...(r.xyz.bounds?{bounds:r.xyz.bounds}:{})},
    paint:{'raster-opacity':r.opacity,...(r.xyz.nearest?{'raster-resampling':'nearest'}:{})}});
  function checkCompare(c){
    const l=active.get(c.left), r=active.get(c.right);
    if(!['swipe','side-by-side','difference'].includes(c.mode)) throw err('bad_spec',`Unknown compare mode "${c.mode}"`);
    if(!l||!r) throw err('not_found','Both layers must be on the map to compare them');
    if(D.is3d) throw err('needs_2d','Compare works on the 2D map. Switch to 2D first.');
    if(c.rightYear!=null&&!(r.xyz&&(r.xyz.years||[]).map(Number).includes(+c.rightYear))) throw err('bad_time',`${nameOf(r.d)} has no year ${c.rightYear}`);
    if(c.left===c.right&&c.rightYear==null) throw err('bad_spec','To compare a layer with itself, give the right side a year');
    if(c.mode==='difference'){
      if(!isDem(l)||!isDem(r)) throw err('bad_spec','A difference needs two layers that carry values (forest carbon, ED v3, canopy gaps)');
      if(unitOf(l)!==unitOf(r)) throw err('bad_spec',`A difference needs one unit: these are ${unitOf(l)||'unitless'} and ${unitOf(r)||'unitless'}`);
    }
  }
  function setCompare(c){
    if(!c){ if(cmp) endCompare(); return; }
    c={mode:c.mode,left:c.left,right:c.right,...(c.rightYear!=null?{rightYear:+c.rightYear}:{})};
    checkCompare(c); endCompare(true); cmp=c; syncCompare(); D.changed('layers'); render();
  }
  function endCompare(quiet){
    const c=cmp; cmp=null; clearTimeout(cmpT);
    for(const el of [wrap,bar,tagL,tagR]) el.hidden=true;
    dropDiff();
    if(cmpMap){ cmpMap.remove(); cmpMap=null; D.map.off('move',camFromMain); }
    if(c) for(const id of new Set([c.left,c.right])){ const r=active.get(id); if(r) showOn(D.map,r,r.visible); }
    D.renderLegends(); if(!quiet){ D.changed('layers'); render(); }
  }
  const sideLabel=(r,year)=>{ const s=scenOf(r.d.id); return s?`${s.family_name}, ${s.name}`:nameOf(r.d).replace(/\s*\([^)]*\)\s*$/,''); };
  const dated=(r,year)=>sideLabel(r)+(year&&year!=='static'?`, ${year}`:'');
  function syncCompare(){
    if(!cmp) return;
    const l=active.get(cmp.left), r=active.get(cmp.right);
    if(!l||!r){ D.toast('Compare ended: one of its layers was switched off',3500); endCompare(); return; }
    const on=!D.is3d; for(const el of [wrap,bar,tagL,tagR]) el.hidden=!on; if(!on) return;
    const diff=cmp.mode==='difference', side=cmp.mode==='side-by-side', ry=cmp.rightYear??r.day;
    const one=scenOf(cmp.left)&&scenOf(cmp.right)&&l.day===ry&&scenOf(cmp.left).family===scenOf(cmp.right).family;
    tagL.textContent=diff?(one?`${scenOf(cmp.left).family_name}, ${ry}: ${scenOf(cmp.right).name} minus ${scenOf(cmp.left).name}`:`${dated(r,ry)} minus ${dated(l,l.day)}`):dated(l,l.day);
    tagR.textContent=dated(r,ry);
    if(diff){ wrap.hidden=bar.hidden=tagR.hidden=true; showOn(D.map,l,false); showOn(D.map,r,false); syncDiff(l,r,ry); place(); return; }
    if(cmp.left!==cmp.right) showOn(D.map,r,false);
    showOn(D.map,l,true);
    const st=D.map.getStyle();
    const L=new Set(lidsOf(l)), R=new Set(lidsOf(r));
    if(cmp.left!==cmp.right) st.layers=st.layers.filter(x=>!L.has(x.id));
    for(const x of st.layers) if(R.has(x.id)) x.layout={...x.layout,visibility:'visible'};
    if(cmp.rightYear!=null){
      const d=rasterOf(r,cmp.rightYear), i=st.layers.findIndex(x=>x.id===r.lyrId), x={id:r.lyrId,type:'raster',source:r.srcId,paint:d.paint};
      st.sources[r.srcId]=d.src;
      if(i>=0) st.layers[i]=x; else st.layers.splice(Math.max(0,st.layers.findIndex(q=>q.id==='foot-fill')),0,x);
    }
    const used=new Set(st.layers.map(x=>x.source)); if(st.terrain) used.add(st.terrain.source);   // globe relief: no layer names it
    for(const k of Object.keys(st.sources)) if(!used.has(k)) delete st.sources[k];
    wrap.classList.toggle('side',side); bar.classList.toggle('fixed',side);
    if(!cmpMap){
      const m=cmpMap=new D.maplibregl.Map({container:wrap.firstElementChild,style:st,attributionControl:false,interactive:side,center:D.map.getCenter(),zoom:D.map.getZoom()});
      m.on('styleimagemissing',e=>{ const im=D.map.getImage(e.id); if(im&&!m.hasImage(e.id)) m.addImage(e.id,im.data,{pixelRatio:im.pixelRatio,sdf:im.sdf}); });
      m.on('error',()=>{});                                     // the first map reports tile errors
      if(side){ m.on('move',camFromSide); m.on('click',e=>D.showPixelValues(e.lngLat)); }
      D.map.on('move',camFromMain);
    }else{ const m=cmpMap, go=()=>m===cmpMap&&m.setStyle(st,{diff:true}); m.isStyleLoaded()?go():m.once('idle',go); }
    place(); camFromMain();
  }
  function place(){
    const p=cmp&&cmp.mode==='side-by-side'?50:pos, diff=cmp&&cmp.mode==='difference';
    bar.style.left=p+'%'; bar.setAttribute('aria-valuenow',Math.round(p));
    wrap.style.clipPath=wrap.classList.contains('side')?'none':`inset(0 0 0 ${p}%)`;
    tagL.style.cssText=diff?'left:50%;transform:translateX(-50%)':`right:calc(${100-p}% + 12px)`; tagR.style.left=`calc(${p}% + 12px)`;
    tagL.classList.toggle('mid',!!diff);
  }
  function camFromMain(){
    if(!cmpMap||camLock) return; camLock=true;
    const m=D.map, c=m.getContainer(), side=cmp.mode==='side-by-side';
    cmpMap.jumpTo({center:side?m.unproject([c.clientWidth/4,c.clientHeight/2]):m.getCenter(),zoom:m.getZoom(),bearing:m.getBearing(),pitch:m.getPitch()});
    camLock=false;
  }
  function camFromSide(){
    if(!cmpMap||camLock) return; camLock=true;
    D.map.jumpTo({center:cmpMap.getCenter(),zoom:cmpMap.getZoom(),bearing:cmpMap.getBearing(),pitch:cmpMap.getPitch()});
    D.map.panBy([mapEl.clientWidth/4,0],{duration:0});
    camLock=false;
  }
  bar.addEventListener('pointerdown',e=>{
    if(bar.classList.contains('fixed')) return; e.preventDefault(); bar.setPointerCapture(e.pointerId);
    const mv=q=>{ const b=mapEl.getBoundingClientRect(); pos=Math.max(2,Math.min(98,(q.clientX-b.left)/b.width*100)); place(); };
    bar.addEventListener('pointermove',mv); bar.addEventListener('pointerup',()=>bar.removeEventListener('pointermove',mv),{once:true});
  });
  bar.addEventListener('keydown',e=>{ const d={ArrowLeft:-2,ArrowRight:2}[e.key]; if(d&&!bar.classList.contains('fixed')){ e.preventDefault(); e.stopPropagation(); pos=Math.max(2,Math.min(98,pos+d)); place(); } });

  // --- difference: right − left, brown below zero and green above, as the carbon change layers.
  const DIFF=[[-1,'#543005'],[-.5,'#bf812d'],[-.2,'#dfc27d'],[-.04,'#f6e8c3'],[0,'#f5f5f5'],[.04,'#c7eae5'],[.2,'#80cdc1'],[.5,'#35978f'],[1,'#003c30']];
  const nice=v=>{ const p=10**Math.floor(Math.log10(v||1)), m=v/p; return (m<=1?1:m<=2?2:m<=5?5:10)*p; };
  let diffNow=null, diffSeq=0;
  async function diffTile(l,ly,r,ry,z,x,y){
    const [a,b]=await Promise.all([valueTile(l,ly,z,x,y),valueTile(r,ry,z,x,y)]); if(!a||!b) return null;
    const e=new Float32Array(a.W*a.H);
    for(let j=0;j<a.H;j++) for(let i=0;i<a.W;i++) e[j*a.W+i]=b.e[Math.floor(j*b.H/a.H)*b.W+Math.floor(i*b.W/a.W)]-a.e[j*a.W+i];
    return {W:a.W,H:a.H,e};
  }
  function dropDiff(){ const m=D.map; diffNow=null; diffSeq++; if(m.getLayer('an-diff')) m.removeLayer('an-diff'); if(m.getSource('an-diff')) m.removeSource('an-diff'); }
  async function syncDiff(l,r,ry){
    const m=D.map, key=[cmp.left,l.day,cmp.right,ry].join('|');
    if(diffNow&&diffNow.key===key){ if(m.getLayer('an-diff')) m.moveLayer('an-diff','foot-fill'); return; }
    dropDiff(); if(!l.day||!ry) return;
    const seq=diffSeq; diffNow={key,l,ly:l.day,r,ry,unit:unitOf(l),top:null};
    // One scale for the whole study area: the 98th percentile of the change, rounded up.
    const z=Math.min(3,l.maxzoom??3,r.maxzoom??3), n=2**z, [w,s,e,nn]=D.studyBbox, all=[];
    for(let x=Math.floor((w+180)/360*n);x<=Math.floor((e+180)/360*n);x++) for(let y=Math.floor(mercY(nn)*n);y<=Math.floor(mercY(s)*n);y++){
      const t=await diffTile(l,l.day,r,ry,z,x,y); if(t) for(const v of t.e) if(v===v) all.push(Math.abs(v)); }
    if(seq!==diffSeq) return;
    all.sort((a,b)=>a-b); diffNow.top=nice(all[Math.floor(all.length*.98)]||1);
    const b=l.xyz.bounds||r.xyz.bounds;
    m.addSource('an-diff',{type:'raster',tiles:[`diffx://${seq}/{z}/{x}/{y}`],tileSize:256,maxzoom:Math.min(l.maxzoom,r.maxzoom),...(b?{bounds:b}:{})});
    m.addLayer({id:'an-diff',type:'raster',source:'an-diff',paint:{'raster-opacity':Math.max(l.opacity,r.opacity),'raster-resampling':'nearest','raster-fade-duration':0}},'foot-fill');
    D.renderLegends(); render();
  }
  // In difference mode the two layers are hidden, so the legend shows the difference instead.
  const hidesLegend=id=>!!(cmp&&cmp.mode==='difference'&&!D.is3d&&(id===cmp.left||id===cmp.right));
  const diffLegend=()=>!cmp||cmp.mode!=='difference'||!diffNow||!diffNow.top||D.is3d?'':`<div><div class="lg-t">${esc(tagL.textContent)} <span style="font-weight:500;color:var(--muted)">(${esc(diffNow.unit)})</span></div>
    <div class="lg-bar" style="background:linear-gradient(to right, ${DIFF.map(([p,c])=>`${c} ${(p+1)*50}%`).join(',')})"></div>
    <div class="lg-tk"><span>≤ −${fmt(diffNow.top)}</span><span>0</span><span>+${fmt(diffNow.top)}+</span></div></div>`;
  const png=async(img,W,H)=>{ const cv=new OffscreenCanvas(W,H); cv.getContext('2d').putImageData(img,0,0); return {data:await (await cv.convertToBlob({type:'image/png'})).arrayBuffer()}; };
  D.maplibregl.addProtocol('diffx',async p=>{
    const [z,x,y]=p.url.split('/').slice(-3).map(Number), d=diffNow, t=d&&await diffTile(d.l,d.ly,d.r,d.ry,z,x,y);
    const W=t?t.W:256, H=t?t.H:256, img=new ImageData(W,H);
    if(t) for(let i=0;i<t.e.length;i++){ const v=t.e[i]; if(v!==v) continue;
      const c=D.demColor(DIFF,Math.max(-1,Math.min(1,v/d.top))); img.data.set([c[0],c[1],c[2],255],i*4); }
    return png(img,W,H);
  });

  // ---------- uncertainty ----------
  // A layer whose row names an `uncertainty` sibling (GEDI: standard error, or the spread inside a
  // cell) can be faded or hatched where that is large against the value itself.
  const UQ_LO=.1, UQ_HI=.5, UQ_HATCH=.3;   // GEDI over the Congo: median error ~10-15% of biomass, ~30% of height; 90th percentile ~20-35% and ~45-60%
  const uqMeta=id=>(D.row(id)||{}).uncertainty||null;
  const UQ_NAME={se:'standard error',sd:'spread inside the cell'};
  function setUncertainty(id,mode='none'){
    const r=active.get(id), u=uqMeta(id);
    if(!r) throw err('not_found',`Layer "${id}" is not on the map`);
    if(mode!=='none'&&!u) throw err('bad_spec',`${nameOf(r.d)} has no uncertainty layer`);
    if(mode==='band') throw err('bad_spec','A band is drawn in charts (showUncertainty), not on the map');
    if(!['none','opacity','hatch','side-by-side'].includes(mode)) throw err('bad_spec',`Unknown uncertainty mode "${mode}"`);
    const was=r.uq;
    if(mode==='side-by-side'){
      r.uq='none'; if(was!=='none') D.rebuildGibs(r);
      return D.showLayers([u.layer],{mode:'add'}).then(()=>{ setCompare({mode:'side-by-side',left:id,right:u.layer}); });
    }
    if((was||'none')!==mode){ r.uq=mode; D.rebuildGibs(r); D.renderLegends(); D.changed('layers'); render(); }
  }
  const uqUrl=(r,u)=>`uqx://${r.uq}/${encodeURIComponent(r.d.id)}/${u.replace(/^https?:\/\//,'')}`;
  const uqOn=r=>!!(r.uq&&r.uq!=='none');
  D.maplibregl.addProtocol('uqx',async p=>{
    const [,mode,id,rest]=/^uqx:\/\/([^/]+)\/([^/]+)\/(.+)$/.exec(p.url), zxy=/(\d+)\/(\d+)\/(\d+)\.\w+$/.exec(rest);
    const r=recOf(decodeURIComponent(id)), s=recOf(uqMeta(r.d.id).layer);
    const m=await gibsValues('https://'+rest,palOf(r));
    const q=await valueTile(s,null,+zxy[1],+zxy[3],+zxy[2]);      // WMTS order in the path: z/y/x
    const out=new ImageData(new Uint8ClampedArray(m.img.data),m.W,m.H), o=out.data;
    for(let j=0;j<m.H;j++) for(let i=0;i<m.W;i++){
      const k=j*m.W+i, v=m.e[k]; if(!o[k*4+3]) continue;
      const rel=q&&v>0&&q.e[k]===q.e[k]?q.e[k]/v:Infinity;        // no error estimate: treat as the least certain
      if(mode==='opacity') o[k*4+3]=255*(1-.88*Math.max(0,Math.min(1,(rel-UQ_LO)/(UQ_HI-UQ_LO))));
      else if(rel>UQ_HATCH&&(i+j)%8<3){ o[k*4]=o[k*4+1]=o[k*4+2]=235; }
    }
    return png(out,m.W,m.H);
  });
  function uqLegend(r){
    if(!uqOn(r)) return '';
    const n=UQ_NAME[uqMeta(r.d.id).kind];
    return `<div class="lg-f"><span>${r.uq==='opacity'?`Faded as the ${n} grows from ${UQ_LO*100}% to ${UQ_HI*100}% of the value`:`Striped where the ${n} is over ${UQ_HATCH*100}% of the value`}</span></div>`;
  }

  // ---------- scenarios ----------
  const family=fam=>D.rows().filter(x=>x.scenario&&x.scenario.family===fam);
  async function setScenario(fam,key){
    const all=family(fam), to=all.find(x=>x.scenario.key===key); if(!to) throw err('not_found',`No scenario "${key}" in ${fam}`);
    const on=stack.filter(id=>all.some(x=>x.id===id)), top=on[on.length-1], old=active.get(top);
    if(on.length===1&&top===to.id) return;
    const op=old&&old.opacity, at=old?stack.indexOf(top):-1, c=cmp;
    if(c&&on.some(id=>id!==to.id&&(id===c.left||id===c.right))) endCompare(true);
    await D.showLayers([to.id],{mode:'add'});
    if(op!=null) D.setOpacity(to.id,op);
    if(at>=0){ stack.splice(stack.indexOf(to.id),1); stack.splice(at,0,to.id); }
    for(const id of on) if(id!==to.id) D.dropLayer(id);
    D.restack(); D.renderLegends(); render();
  }

  // ---------- charts ----------
  // ChartRequest: {kind:'timeseries'|'histogram'|'scenario-bars', layers, geometry, reducer?, showUncertainty?, year?}.
  // The band is the 5th–95th percentile of the cells in the area: how much places differ, which is
  // what the tiles hold. It is not model uncertainty, and the chart says so.
  const charts=new Map(); let chartSeq=0;
  const SLOT={ssp126:1,ssp245:2,ssp585:3,ssp245_bau:4};
  const fmt=v=>v==null?'–':Math.abs(v)>=1000?Math.round(v).toLocaleString('en-US'):String(+v.toFixed(Math.abs(v)>=100?0:Math.abs(v)>=1?1:3));
  const areaName=g=>g.type==='Point'?`${g.coordinates[1].toFixed(2)}°, ${g.coordinates[0].toFixed(2)}°`:'area mean';
  const shortName=id=>{ const s=scenOf(id); return s?s.name:sideLabel(recOf(id)); };
  async function openChart(q){
    const ids=q.layers||[], recs=ids.map(recOf), red=q.reducer||'mean', g=q.geometry;
    if(!['timeseries','histogram','scenario-bars'].includes(q.kind)) throw err('bad_spec',`Unknown chart "${q.kind}"`);
    if(!ids.length||recs.some(r=>!r)) throw err('not_found','A chart needs layers from the catalog');
    if(!g) throw err('bad_spec','A chart needs a geometry');
    if(!['mean','median','min','max'].includes(red)) throw err('bad_spec',`Reducer "${red}" is not available (mean, median, min or max)`);
    if(recs.some(r=>!numeric(r))) throw err('bad_spec','This layer is a picture: it has no values to chart');
    if(ids.length>4) throw err('bad_spec','A chart takes at most four layers');
    const unit=unitOf(recs[0]); if(recs.some(r=>unitOf(r)!==unit)) throw err('bad_spec','Layers on one chart must share a unit');
    const slot=ids.map((id,i)=>{ const s=scenOf(id); return s&&ids.every(scenOf)?SLOT[s.key]:i+1; });
    const series=[]; let x='year', title, year=null, cut=false;
    if(q.kind==='timeseries'){
      if(recs.some(r=>yearsOf(r).length<2)) throw err('bad_spec','A time series needs a yearly layer');
      const jobs=recs.flatMap((r,i)=>yearsOf(r).map(y=>({r,i,y}))), C=commonCells(await pool(jobs,6,j=>sampleArea(j.r,j.y,g))); cut=C.cut;
      for(const [i,r] of recs.entries()){
        const ys=yearsOf(r), at=jobs.findIndex(j=>j.i===i), st=ys.map((y,k)=>stats(C.S[at+k]));
        series.push({id:ids[i],name:shortName(ids[i]),slot:slot[i],pts:ys.map((y,k)=>st[k]&&{x:y,y:st[k][red],lo:st[k].p05,hi:st[k].p95}).filter(Boolean)});
      }
    }else{
      const yr=r=>{ const ys=yearsOf(r); if(!ys.length) return null; if(q.year!=null){ if(!ys.includes(+q.year)) throw err('bad_time',`No data for ${q.year}`); return +q.year; }
        const d=+(D.xyzYear(r)||0); return ys.includes(d)?d:ys[ys.length-1]; };
      year=yr(recs[0]);
      const S=await Promise.all(recs.map(async r=>sampleArea(r,yr(r),g)));
      if(q.kind==='scenario-bars'){ x='scenario'; const C=commonCells(S); cut=C.cut; C.S.forEach((s,i)=>{ const t=stats(s); if(t) series.push({id:ids[i],name:shortName(ids[i]),slot:slot[i],pts:[{x:shortName(ids[i]),y:t[red],lo:t.p05,hi:t.p95}]}); }); }
      else{
        x=unit||'value';
        if(g.type==='Point') throw err('bad_spec','A histogram needs an area, not a point');
        if(ids.length>1) throw err('bad_spec','A histogram takes one layer');
        const s=S[0], t=stats(s);
        if(t){ const lo=Math.min(0,t.min), hi=t.max, k=nice((hi-lo||1)/16), a=Math.floor(lo/k), n=Math.max(1,Math.ceil(hi/k+1e-9)-a), h=new Array(n).fill(0), tot=s.w.reduce((p,c)=>p+c,0);
          s.v.forEach((v,i)=>{ h[Math.min(n-1,Math.floor(v/k)-a)]+=s.w[i]/tot*100; });
          series.push({id:ids[0],name:shortName(ids[0]),slot:1,pts:h.map((y,i)=>({x:(a+i)*k,x1:(a+i+1)*k,y}))}); }
      }
    }
    if(!series.some(s=>s.pts.length)) throw err('no_data','These layers have no data there');
    const fam=scenOf(ids[0]);
    title=(fam&&ids.length>1?fam.family_name:sideLabel(recs[0]))+(year?`, ${year}`:'');
    const id='chart-'+(++chartSeq), c={id,req:{...q,layers:[...ids]},title,unit,x,series,
      sub:q.kind==='histogram'?`share of the area, % · x: ${unit}`:`${unit?unit+' · ':''}${g.type==='Point'?areaName(g):red==='mean'?'area mean':'area '+red}`};
    if(cut) c.sub+=q.kind==='timeseries'?' · only cells with data in every year':' · only cells every scenario has';
    if(hasBand(c)) c.sub+=` · ${q.kind==='timeseries'?'band':'whiskers'}: 5th–95th percentile of cells, not model uncertainty`;
    charts.set(id,c); D.changed('layers'); render();
    return {id,title,units:unit,series:series.map(({id,name,pts})=>({layer:id,name,points:pts})),close:()=>closeChart(id)};
  }
  function closeChart(id){ if(charts.delete(id)){ D.changed('layers'); render(); } }

  const ticks=(lo,hi,n=4)=>{ const s=nice((hi-lo)/n||1), o=[]; for(let v=Math.ceil(lo/s-1e-9)*s;v<=hi+s*1e-6;v+=s) o.push(+v.toPrecision(10)); return o; };
  // Bands of several lines would only pile up, so a line chart draws one for a single series.
  const hasBand=c=>!!c.req.showUncertainty&&c.req.geometry.type!=='Point'&&(c.req.kind==='scenario-bars'||c.req.kind==='timeseries'&&c.series.length===1);
  function chartSvg(c){
    const W=330,H=170,L=40,T=8,B=20, kind=c.req.kind, band=hasBand(c);
    const P=c.series.flatMap(s=>s.pts), R=kind==='timeseries'&&c.series.length>1?14:8;
    let lo=Math.min(...P.map(p=>band?p.lo:p.y)), hi=Math.max(...P.map(p=>band?p.hi:p.y));
    if(kind!=='timeseries'){ lo=Math.min(0,lo); hi=Math.max(0,hi); }
    if(lo===hi){ hi+=Math.abs(hi)*.1||1; lo-=kind==='timeseries'?Math.abs(lo)*.1||1:0; }
    const pad=(hi-lo)*.06; if(hi>0||kind==='timeseries') hi+=pad; if(lo<0||kind==='timeseries') lo-=pad;
    const Y=v=>T+(H-T-B)*(1-(v-lo)/(hi-lo)), PW=W-L-R;
    let g=ticks(lo,hi).map(v=>`<line class="an-g${v===0?' z':''}" x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L-5}" y="${Y(v)+3}" text-anchor="end">${fmt(v)}</text>`).join(''), xs;
    if(kind==='timeseries'){
      const x0=Math.min(...P.map(p=>p.x)), x1=Math.max(...P.map(p=>p.x)), X=v=>L+PW*(v-x0)/(x1-x0||1);
      const ty=ticks(x0,x1,5).filter(v=>Number.isInteger(v)); g+=ty.map(v=>`<text x="${X(v)}" y="${H-5}" text-anchor="middle">${v}</text>`).join('');
      if(band) g+=c.series.map(s=>`<path d="M${s.pts.map(p=>`${X(p.x)},${Y(p.hi)}`).join('L')}L${[...s.pts].reverse().map(p=>`${X(p.x)},${Y(p.lo)}`).join('L')}Z" fill="var(--an-${s.slot})" opacity=".1"/>`).join('');
      g+=c.series.map(s=>{ const e=s.pts[s.pts.length-1]; return `<path class="an-l" d="M${s.pts.map(p=>`${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join('L')}" stroke="var(--an-${s.slot})"/><circle class="an-e" cx="${X(e.x)}" cy="${Y(e.y)}" r="4" fill="var(--an-${s.slot})"/>`; }).join('');
      g+=`<line class="an-x" y1="${T}" y2="${H-B}" visibility="hidden"/>`; xs={x0,x1,L,PW,W};
    }else if(kind==='histogram'){
      const p=c.series[0].pts, w=PW/p.length;
      g+=p.map((q,i)=>`<rect class="an-b" data-t="${esc(`${fmt(q.x)} to ${fmt(q.x1)} ${c.unit}: ${fmt(q.y)}% of the area`)}" x="${L+i*w+1}" width="${Math.max(1,w-2)}" y="${Y(q.y)}" height="${Math.max(0,Y(0)-Y(q.y))}" fill="var(--an-1)"/>`).join('');
      const st=Math.ceil(p.length/5); g+=p.filter((_,i)=>i%st===0).map((q,i)=>`<text x="${L+i*st*w}" y="${H-5}" text-anchor="middle">${fmt(q.x)}</text>`).join('');
    }else{
      const w=PW/c.series.length, bw=Math.min(24,w*.6);
      g+=c.series.map((s,i)=>{ const p=s.pts[0], x=L+w*(i+.5), a=Math.min(Y(p.y),Y(0)), h=Math.abs(Y(p.y)-Y(0)), up=p.y>=0;
        return `<g data-t="${esc(`${s.name}: ${fmt(p.y)} ${c.unit}${band?` (cells ${fmt(p.lo)} to ${fmt(p.hi)})`:''}`)}"><rect x="${x-w/2}" width="${w}" y="${T}" height="${H-T-B}" fill="transparent"/>
          <rect x="${x-bw/2}" width="${bw}" y="${a}" height="${h}" rx="${Math.min(4,h/2)}" fill="var(--an-${s.slot})"/>${h>8?`<rect x="${x-bw/2}" width="${bw}" y="${up?a+h-4:a}" height="4" fill="var(--an-${s.slot})"/>`:''}
          ${band?`<path class="an-w" d="M${x},${Y(p.lo)}V${Y(p.hi)}M${x-4},${Y(p.lo)}h8M${x-4},${Y(p.hi)}h8"/>`:`<text class="v" x="${x}" y="${up?a-4:a+h+11}" text-anchor="middle">${fmt(p.y)}</text>`}</g>`; }).join('');
    }
    return {svg:`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(c.title)}">${g}</svg>`,xs};
  }
  const rowsOf=c=>{
    if(c.req.kind==='timeseries'){ const ys=[...new Set(c.series.flatMap(s=>s.pts.map(p=>p.x)))].sort((a,b)=>a-b), M=c.series.map(s=>new Map(s.pts.map(p=>[p.x,p.y])));
      return [['year',...c.series.map(s=>s.name)],...ys.map(y=>[y,...M.map(m=>m.has(y)?+m.get(y).toFixed(3):'')])]; }
    if(c.req.kind==='histogram') return [['from','to','share_pct'],...c.series[0].pts.map(p=>[p.x,p.x1,+p.y.toFixed(3)])];
    return [['scenario',c.req.reducer||'mean','cells_p05','cells_p95'],...c.series.map(s=>[s.name,...['y','lo','hi'].map(k=>+s.pts[0][k].toFixed(3))])];
  };
  function chartCard(c){
    const {svg,xs}=chartSvg(c), rows=rowsOf(c), multi=c.series.length>1;
    const el=$(`<div class="an-card"><div class="an-ch"><div><b>${esc(c.title)}</b><small>${esc(c.sub)}</small></div>
      <button class="an-ic" data-do="csv" title="Download as CSV">CSV</button><button class="an-ic" data-do="x" title="Close chart" aria-label="Close chart">×</button></div>
      ${multi&&c.req.kind==='timeseries'?`<div class="an-lg">${c.series.map(s=>`<span><i style="background:var(--an-${s.slot})"></i>${esc(s.name)}</span>`).join('')}</div>`:''}
      <div class="an-plot">${svg}<div class="an-tip" hidden></div></div>
      ${c.req.kind==='scenario-bars'?`<div class="an-lg">${c.series.map(s=>`<span><i style="background:var(--an-${s.slot})"></i>${esc(s.name)}</span>`).join('')}</div>`:''}
      <details><summary>Table</summary><div class="an-tb"><table>${rows.map((r,i)=>`<tr>${r.map(v=>`<${i?'td':'th'}>${esc(v)}</${i?'td':'th'}>`).join('')}</tr>`).join('')}</table></div></details></div>`);
    el.querySelector('[data-do=x]').onclick=()=>closeChart(c.id);
    el.querySelector('[data-do=csv]').onclick=()=>save(new Blob([rows.map(r=>r.map(v=>/[",]/.test(v)?`"${String(v).replace(/"/g,'""')}"`:v).join(',')).join('\n')+'\n'],{type:'text/csv'}),`bddt-${c.title.replace(/[^a-z0-9]+/gi,'-').toLowerCase()}.csv`);
    const plot=el.querySelector('.an-plot'), tip=el.querySelector('.an-tip'), sv=el.querySelector('svg');
    plot.onpointerleave=()=>{ tip.hidden=true; const l=sv.querySelector('.an-x'); if(l) l.setAttribute('visibility','hidden'); };
    plot.onpointermove=e=>{
      const b=plot.getBoundingClientRect(), px=e.clientX-b.left; let h='';
      if(xs){ const y=Math.round(xs.x0+((px/b.width*xs.W)-xs.L)/xs.PW*(xs.x1-xs.x0)), yy=Math.max(xs.x0,Math.min(xs.x1,y)), l=sv.querySelector('.an-x'), X=xs.L+xs.PW*(yy-xs.x0)/(xs.x1-xs.x0||1);
        l.setAttribute('x1',X); l.setAttribute('x2',X); l.setAttribute('visibility','visible');
        h=`<b>${yy}</b>`+c.series.map(s=>{ const p=s.pts.find(q=>q.x===yy); return `<span><i style="background:var(--an-${s.slot})"></i>${multi?esc(s.name)+' ':''}${p?`${fmt(p.y)} ${esc(c.unit)}`:'no data'}</span>`; }).join('');
      }else{ const t=e.target.closest('[data-t]'); if(t) h=`<span>${t.dataset.t.replace(/</g,'&lt;')}</span>`; }
      tip.hidden=!h; tip.innerHTML=h; tip.style.left=Math.max(0,Math.min(b.width-tip.offsetWidth,px+10))+'px';
    };
    return el;
  }

  // ---------- export ----------
  const save=(blob,name)=>{ const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),60000); };
  const grab=m=>new Promise((res,rej)=>{ const t=setTimeout(()=>rej(err('export_failed','The map did not draw in time')),8000);
    m.once('render',()=>{ clearTimeout(t); const s=m.getCanvas(), c=document.createElement('canvas'); c.width=s.width; c.height=s.height; c.getContext('2d').drawImage(s,0,0); res(c); }); m.triggerRepaint(); });
  function legendOf(r){
    const {unit}=D.labelUnitFor(r), title=nameOf(r.d)+(unit?` (${unit})`:''), day=r.day&&r.day!=='static'?String(r.day):'';
    if(isDem(r)){ const st=r.xyz.dem.stops, lo=Math.min(0,st[0][0]), hi=st[st.length-1][0]; return {title,day,grad:st.map(([m,c])=>[(m-lo)/(hi-lo),c]),ends:[lo<0?'≤ '+fmt(lo):'0',fmt(hi)+'+']}; }
    const p=r.gibs&&D.palettes[r.gibs.palette];
    if(p&&!p.categorical&&p.ramp&&p.ramp.length){ const R=p.ramp, n=R.length, a=R[0], z=R[n-1];
      return {title,day,grad:R.map(([c],i)=>[i/(n-1||1),`rgb(${c})`]),ends:[fmt(a[1]??a[2]),fmt(z[2]??z[1])],note:uqOn(r)?(r.uq==='opacity'?'faded where uncertain':'striped where uncertain'):''}; }
    if(p&&p.categorical) return {title,day,cls:Object.entries(p.classes||{}).slice(0,18).map(([k,n])=>[D.rgbCss(p,+k),n])};
    if(r.xyz&&r.xyz.legend&&r.xyz.legend.classes) return {title,day,cls:r.xyz.legend.classes.filter(([c])=>!(r.xyz.clear||[]).includes(c))};
    if(r.resc&&D.cmapStops[r.cmap]){ const s=D.cmapStops[r.cmap], k=D.labelUnitFor(r).kShift||0, [a,b]=r.resc.split(',').map(Number); return {title,day,grad:s.map((c,i)=>[i/(s.length-1),c]),ends:[fmt(a+k),fmt(b+k)]}; }
    return {title,day};
  }
  function wrapText(g,t,w){ const out=[]; let l=''; for(const q of String(t).split(' ')){ if(l&&g.measureText(l+' '+q).width>w){ out.push(l); l=q; } else l=l?l+' '+q:q; } if(l) out.push(l); return out; }
  // The legend, date and credits, drawn at `k` canvas pixels per CSS pixel.
  function drawLegend(g,W,H,k,stamp){
    const font=(s,w=400)=>{ g.font=`${w} ${s*k}px system-ui,sans-serif`; }, bw=210*k, pad=9*k, items=[];
    if(diffNow&&diffNow.top) items.push({title:tagL.textContent+` (${diffNow.unit})`,grad:DIFF.map(([p,c])=>[(p+1)/2,c]),ends:['≤ −'+fmt(diffNow.top),'+'+fmt(diffNow.top)+'+']});
    else{ const ids=[...stack].reverse().filter(id=>active.get(id).visible), fam=new Set(); for(const id of ids){ const r=active.get(id), L=legendOf(r); if(cmp&&id===cmp.right&&cmp.rightYear!=null&&cmp.left===id) L.day=`${L.day} | ${cmp.rightYear}`; const s=r.ser&&r.ser.id; if(s){ if(fam.has(s)) continue; fam.add(s); } items.push(L); } }
    font(10,600); let h=pad; const lay=items.map(L=>{ font(10,600); const t=wrapText(g,L.title,bw-2*pad), y=h; h+=t.length*13*k+(L.grad?24*k:0)+(L.cls?L.cls.length*13*k:0)+((L.day||L.note)?12*k:0)+8*k; return {L,t,y}; });
    if(items.length){
      const x=W-bw-12*k, y0=Math.max(8*k,H-h-34*k); g.fillStyle='rgba(20,22,24,.86)'; g.beginPath(); g.roundRect(x,y0,bw,h,7*k); g.fill();
      for(const {L,t,y} of lay){ let q=y0+y+9*k; g.fillStyle='#fff'; font(10,600); for(const s of t){ g.fillText(s,x+pad,q); q+=13*k; }
        if(L.grad){ const gr=g.createLinearGradient(x+pad,0,x+bw-pad,0); for(const [p,c] of L.grad) gr.addColorStop(Math.max(0,Math.min(1,p)),c); g.fillStyle=gr; g.fillRect(x+pad,q-6*k,bw-2*pad,8*k); g.fillStyle='#d4d6d8'; font(9); g.fillText(L.ends[0],x+pad,q+12*k); g.textAlign='right'; g.fillText(L.ends[1],x+bw-pad,q+12*k); g.textAlign='left'; q+=24*k; }
        for(const [c,n] of L.cls||[]){ g.fillStyle=c; g.fillRect(x+pad,q-8*k,9*k,9*k); g.fillStyle='#d4d6d8'; font(9); g.fillText(wrapText(g,n,bw-2*pad-16*k)[0],x+pad+14*k,q); q+=13*k; }
        if(L.day||L.note){ g.fillStyle='#b4b8bb'; font(9); g.fillText([L.day,L.note].filter(Boolean).join(' · '),x+pad,q); } }
    }
    const src=[...new Set(stack.map(id=>active.get(id)).filter(r=>r.visible).map(r=>(D.row(r.d.id)||{}).src||r.d.src||'').filter(Boolean))].join(' · ');
    font(9); const cr=wrapText(g,`Data: ${src||'basemap only'}. Basemap: ${D.basemapCredit()}. BDDT viewer.`,W-40*k).slice(0,2), ch=(cr.length*12+6)*k;
    g.fillStyle='rgba(20,22,24,.75)'; g.fillRect(0,H-ch,W,ch); g.fillStyle='#e1e1e1'; cr.forEach((s,i)=>g.fillText(s,8*k,H-ch+(12+i*12)*k));
    if(stamp){ font(22,700); const w=g.measureText(stamp).width; g.fillStyle='rgba(20,22,24,.8)'; g.beginPath(); g.roundRect(12*k,12*k,w+20*k,34*k,7*k); g.fill(); g.fillStyle='#fff'; g.fillText(stamp,22*k,37*k); }
  }
  // One picture of what is on screen: the map, the compare overlay, and the legend if asked.
  async function frame({width,height,includeLegend,stamp}={}){
    const a=D.is3d?D.grab3d():await grab(D.map), b=cmpMap&&!D.is3d?await grab(cmpMap):null;
    const W=Math.round(width||(height?height*a.width/a.height:a.width)), H=Math.round(height||W*a.height/a.width), c=document.createElement('canvas'); c.width=W; c.height=H;
    const g=c.getContext('2d',{willReadFrequently:true}); g.fillStyle='#0f1010'; g.fillRect(0,0,W,H); g.drawImage(a,0,0,W,H);
    const k=W/mapEl.clientWidth, kt=Math.max(k,W/1100);
    if(b){ const side=cmp.mode==='side-by-side', x=Math.round(W*(side?.5:pos/100));
      if(side) g.drawImage(b,x,0,W-x,H); else{ g.save(); g.beginPath(); g.rect(x,0,W-x,H); g.clip(); g.drawImage(b,0,0,W,H); g.restore(); }
      g.fillStyle='#fff'; g.fillRect(x-1.5*k,0,3*k,H);
      if(includeLegend){ g.font=`600 ${11*kt}px system-ui,sans-serif`; for(const [t,r] of [[tagL.textContent,1],[tagR.textContent,0]]){ const w=g.measureText(t).width+14*kt, X=r?x-10*kt-w:x+10*kt; g.fillStyle='rgba(20,22,24,.85)'; g.fillRect(X,56*kt,w,21*kt); g.fillStyle='#fff'; g.fillText(t,X+7*kt,71*kt); } } }
    if(includeLegend) drawLegend(g,W,H,kt,stamp);
    return c;
  }
  const exportImage=async(o={})=>{ const c=await frame(o); return new Promise((res,rej)=>c.toBlob(b=>b?res(b):rej(err('export_failed','The map could not be read back')),'image/png')); };
  const MP4=['video/mp4;codecs=avc1.42E01E','video/mp4;codecs=avc1','video/mp4'].find(t=>window.MediaRecorder&&MediaRecorder.isTypeSupported(t));
  const settled=m=>new Promise(res=>{ const t=setTimeout(fin,15000); function fin(){ clearTimeout(t); m.off('idle',fin); res(); } m.on('idle',fin); m.triggerRepaint(); });
  const yearly=()=>{ const s=new Set(); for(const id of stack){ const r=active.get(id); if(r.visible) for(const y of (r.xyz&&r.xyz.years)||[]) s.add(+y); } return [...s].sort((a,b)=>a-b); };
  let exporting=false;
  // Steps by year when a yearly layer is on, else by `stepDays` (default: about 60 frames).
  async function exportAnimation({format='gif',time,stepMs=400,stepDays,width=900,onProgress=()=>{},signal}={}){
    if(exporting) throw err('busy','An export is already running');
    if(!['gif','mp4'].includes(format)) throw err('bad_spec','format is "gif" or "mp4"');
    if(format==='mp4'&&!MP4) throw err('unsupported','This browser cannot record MP4. Use GIF.');
    if(D.is3d) throw err('needs_2d','Animations are exported from the 2D map. Switch to 2D first.');
    const a=Date.parse(time&&time.start), b=Date.parse(time&&time.end); if(!(a<b)) throw err('bad_time','An animation needs a start before its end');
    const ys=yearly(), DAY=864e5, step=(stepDays||Math.max(1,Math.ceil((b-a)/DAY/60)))*DAY;
    const steps=ys.length?ys.filter(y=>Date.UTC(y,11,31)>=a&&Date.UTC(y,0,1)<b).map(y=>[`${y}-07-01`,String(y)])
      :Array.from({length:Math.ceil((b-a)/step)},(_,i)=>{ const d=new Date(a+i*step).toISOString().slice(0,10); return [d,d]; });
    if(steps.length<2) throw err('bad_time','Nothing changes over that range with these layers');
    if(steps.length>150) throw err('too_long',`${steps.length} frames is too many (150 at most). Shorten the range.`);
    exporting=true; const before=D.getTime(), frames=[];
    try{
      for(const [i,[day,label]] of steps.entries()){
        if(signal&&signal.aborted) throw err('aborted','Export cancelled');
        D.setTime({instant:day}); await new Promise(r=>setTimeout(r,120));
        await settled(D.map); if(cmpMap) await settled(cmpMap);
        const c=await frame({width:Math.min(width,D.map.getCanvas().width)&~1,includeLegend:true,stamp:label});
        frames.push(c.getContext('2d').getImageData(0,0,c.width,c.height)); onProgress((i+1)/steps.length*(format==='gif'?.9:.6));
      }
      if(format==='gif'){ await new Promise(r=>setTimeout(r,30)); return encodeGif(frames,stepMs); }
      const c=document.createElement('canvas'); c.width=frames[0].width; c.height=frames[0].height&~1; const g=c.getContext('2d'); g.putImageData(frames[0],0,0);
      const rec=new MediaRecorder(c.captureStream(30),{mimeType:MP4,videoBitsPerSecond:8e6}), parts=[], done=new Promise((res,rej)=>{ rec.onstop=res; rec.onerror=()=>rej(err('export_failed','The video recorder failed')); });
      rec.ondataavailable=e=>e.data.size&&parts.push(e.data); rec.start();
      for(const [i,f] of frames.entries()){ const t=performance.now(); while(performance.now()-t<stepMs){ g.putImageData(f,0,0); await new Promise(r=>setTimeout(r,33)); } onProgress(.6+.4*(i+1)/frames.length); }
      rec.stop(); await done; return new Blob(parts,{type:'video/mp4'});
    }finally{ exporting=false; D.setTime(before); }
  }

  // ---------- the panel ----------
  const ui={year:'',mode:'swipe',left:'',right:'',ry:'',kind:'timeseries',layer:'',all:true,area:'study',box:null,band:false,from:'',to:'',fps:400,fmt:'gif',msg:{},busy:''}; let abort=null;
  const opt=(v,t,cur)=>`<option value="${esc(v)}"${String(v)===String(cur)?' selected':''}>${esc(t)}</option>`;
  const boxGeom=b=>({type:'Polygon',coordinates:[[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]],[b[0],b[1]]]]});
  const say=(k,t,bad)=>{ ui.msg[k]=t&&{t,bad}; render(); };
  const msg=k=>ui.msg[k]?`<div class="an-m${ui.msg[k].bad?' bad':''}" role="status">${esc(ui.msg[k].t)}</div>`:'';
  const run=(k,fn)=>async()=>{ ui.msg[k]=null; try{ await fn(); }catch(e){ if(!e.code) console.error('[analysis]',e); say(k,e.message||String(e),true); } };
  let rT=0;
  function render(){ clearTimeout(rT); rT=setTimeout(draw,30); }
  function draw(){
    if(panel.classList.contains('closed')) return;
    const vis=[...stack].reverse().filter(id=>active.get(id).visible), nm=id=>nameOf(active.get(id)?active.get(id).d:recOf(id).d);
    const fams=[...new Set(D.rows().filter(x=>x.scenario).map(x=>x.scenario.family))];
    // Every scenario layer can be picked on either side, on the map or not (Compare switches it on),
    // and each family offers its scenario pairs ready-made.
    const sibs=fams.flatMap(f=>family(f).map(x=>x.id)).filter(id=>!vis.includes(id));
    const pairs=fams.map(f=>{ const F=family(f); return [F[0].scenario.family_name,F.flatMap((a,i)=>F.slice(i+1).map(b=>[a,b]))]; });
    const any=[...vis,...sibs];
    if(!any.includes(ui.left)) ui.left=vis[0]||sibs[0]||''; if(!any.includes(ui.right)) ui.right=vis.find(id=>id!==ui.left)||sibs.find(id=>id!==ui.left)||ui.left;
    const pairNow=`${ui.left}|${ui.right}`, pairOpt=(a,b)=>opt(`${a.id}|${b.id}`,`${a.scenario.name} | ${b.scenario.name}`,pairNow);
    const sides=sel=>`${vis.map(id=>opt(id,nm(id),sel)).join('')}${sibs.length?`<optgroup label="Scenarios (switched on by Compare)">${sibs.map(id=>opt(id,nm(id),sel)).join('')}</optgroup>`:''}`;
    const rr=ui.right&&recOf(ui.right), ry=rr&&rr.xyz&&rr.xyz.years||[]; if(ui.ry&&!ry.map(String).includes(String(ui.ry))) ui.ry='';
    const num=vis.filter(id=>numeric(active.get(id))); if(!num.includes(ui.layer)) ui.layer=num[0]||'';
    const cr=ui.layer&&active.get(ui.layer), cs=ui.layer&&scenOf(ui.layer), uq=vis.filter(uqMeta), ys=yearly();
    if(ui.year&&!(cr&&yearsOf(cr).includes(+ui.year))) ui.year='';
    const kinds=[['timeseries','Change over time',cr&&yearsOf(cr).length>1],['histogram','Distribution of values',!!cr],['scenario-bars','Scenarios side by side',!!cs]].filter(k=>k[2]);
    if(kinds.length&&!kinds.some(k=>k[0]===ui.kind)) ui.kind=kinds[0][0];
    if(ys.length){ if(!ys.includes(+ui.from)) ui.from=ys[0]; if(!ys.includes(+ui.to)) ui.to=ys[ys.length-1]; }
    else if(D.domain&&!/-/.test(ui.from)){ ui.to=D.day(Math.min(D.domain.t1,Date.now())); ui.from=D.day(Math.max(D.domain.t0,Date.parse(ui.to)-30*864e5)); }
    const scroll=body.scrollTop, focus=document.activeElement&&body.contains(document.activeElement)&&document.activeElement.dataset.k;
    body.innerHTML=`
    <section><h4>Scenario</h4>${fams.map(f=>{ const F=family(f); return `<div class="an-l1">${esc(F[0].scenario.family_name)}</div><div class="an-seg" role="group" aria-label="${esc(F[0].scenario.family_name)} scenario">${F.map(x=>`<button data-sc="${esc(f)}|${esc(x.scenario.key)}" aria-pressed="${vis.includes(x.id)}">${esc(x.scenario.name)}</button>`).join('')}</div>`; }).join('')}${msg('sc')}</section>
    <section><h4>Compare</h4>${any.length?`<div class="an-seg" role="group" aria-label="Compare mode">${[['swipe','Swipe'],['side-by-side','Side by side'],['difference','Difference']].map(([k,t])=>`<button data-cm="${k}" aria-pressed="${ui.mode===k}">${t}</button>`).join('')}</div>
      ${pairs.length?`<label>Scenario pair <select data-k="pair">${opt('','choose a pair, left | right',pairNow)}${pairs.map(([n,P])=>`<optgroup label="${esc(n)}">${P.map(([a,b])=>pairNow===`${b.id}|${a.id}`?pairOpt(b,a):pairOpt(a,b)).join('')}</optgroup>`).join('')}</select></label>`:''}
      <label>Left <select data-k="left">${sides(ui.left)}</select></label>
      <label>Right <select data-k="right">${sides(ui.right)}</select></label>
      ${ry.length?`<label>Right year <select data-k="ry">${opt('','same as the time bar',ui.ry)}${[...ry].reverse().map(y=>opt(y,y,ui.ry)).join('')}</select></label>`:''}
      <div class="an-r"><button class="btn" data-a="cmp">${cmp?'Update':'Compare'}</button><button class="btn ghost" data-a="swap" title="Swap left and right">Swap</button>${cmp?'<button class="btn ghost" data-a="cmpx">Stop comparing</button>':''}</div>`:'<p>Switch on a layer first.</p>'}${msg('cmp')}</section>
    <section><h4>Uncertainty</h4>${uq.length?uq.map(id=>`<label>${esc(nm(id))} <select data-uq="${esc(id)}">${[['none','Not shown'],['opacity','Fade where uncertain'],['hatch','Stripe where uncertain'],['side-by-side','Side by side']].map(([k,t])=>opt(k,t,active.get(id).uq||'none')).join('')}</select></label><p>From its ${UQ_NAME[uqMeta(id).kind]} layer.</p>`).join(''):'<p>Available for GEDI biomass and GEDI canopy height. Switch one on to use it.</p>'}${msg('uq')}</section>
    <section><h4>Chart</h4>${num.length?`<label>Layer <select data-k="layer">${num.map(id=>opt(id,nm(id),ui.layer)).join('')}</select></label>
      <label>Chart <select data-k="kind">${kinds.map(([k,t])=>opt(k,t,ui.kind)).join('')}</select></label>
      <label>Where <select data-k="area">${[['study','Study area'],['view','Current view'],...(ui.box?[['box','Drawn box']]:[]),['draw','Draw a box…'],...(D.lastClick?[['point','Last clicked point']]:[])].map(([k,t])=>opt(k,t,ui.area)).join('')}</select></label>
      ${ui.kind!=='timeseries'&&cr&&yearsOf(cr).length?`<label>Year <select data-k="year">${opt('','same as the time bar',ui.year)}${[...yearsOf(cr)].reverse().map(y=>opt(y,y,ui.year)).join('')}</select></label>`:''}
      ${cs&&ui.kind==='timeseries'?`<label class="ck"><input type="checkbox" data-k="all"${ui.all?' checked':''}> All scenarios</label>`:''}
      ${(ui.kind==='scenario-bars'||ui.kind==='timeseries'&&!(cs&&ui.all))&&ui.area!=='point'?`<label class="ck"><input type="checkbox" data-k="band"${ui.band?' checked':''}> Show how much places differ</label>`:''}
      <div class="an-r"><button class="btn" data-a="chart"${ui.busy?' disabled':''}>${ui.busy==='chart'?'Reading…':'Draw chart'}</button></div>`:'<p>Switch on a layer with values, such as forest carbon, ED v3 or GEDI biomass.</p>'}${msg('chart')}<div class="an-cards"></div></section>
    <section><h4>Export</h4><div class="an-r"><button class="btn" data-a="png">Image with legend (PNG)</button></div>
      ${ys.length||D.domain?`<label>Animate from ${ys.length?`<select data-k="from">${ys.map(y=>opt(y,y,ui.from)).join('')}</select> to <select data-k="to">${ys.map(y=>opt(y,y,ui.to)).join('')}</select>`:`<input type="date" data-k="from" value="${esc(ui.from)}"> to <input type="date" data-k="to" value="${esc(ui.to)}">`}</label>
      <label>Speed <select data-k="fps">${[[200,'5 frames/s'],[400,'2.5 frames/s'],[1000,'1 frame/s']].map(([k,t])=>opt(k,t,ui.fps)).join('')}</select> <select data-k="fmt" aria-label="Format">${opt('gif','GIF',ui.fmt)}${MP4?opt('mp4','MP4',ui.fmt):''}</select></label>
      <div class="an-r"><button class="btn" data-a="anim"${ui.busy?' disabled':''}>Export animation</button>${ui.busy==='anim'?'<button class="btn ghost" data-a="stop">Cancel</button>':''}</div>`:''}<div id="anProg"></div>${msg('exp')}</section>`;
    const cards=body.querySelector('.an-cards'); for(const c of charts.values()) cards.append(chartCard(c));
    body.scrollTop=scroll; if(focus) body.querySelector(`[data-k="${focus}"]`)?.focus();
  }
  body.addEventListener('change',e=>{
    const t=e.target, k=t.dataset.k;
    if(t.dataset.uq) return run('uq',()=>setUncertainty(t.dataset.uq,t.value))();
    if(!k) return;
    if(k==='pair'){ if(t.value){ [ui.left,ui.right]=t.value.split('|'); ui.ry=''; } return render(); }
    ui[k]=t.type==='checkbox'?t.checked:t.value;
    if(k==='area'&&t.value==='draw'){ ui.area=ui.box?'box':'study'; panel.classList.add('drawing'); D.drawBox(bb=>{ ui.box=bb; ui.area='box'; }); return; }
    render();
  });
  const doCompare=run('cmp',async()=>{ const off=[...new Set([ui.left,ui.right])].filter(id=>!active.has(id)); if(off.length) await D.showLayers(off,{mode:'add'}); setCompare({mode:ui.mode,left:ui.left,right:ui.right,...(ui.ry?{rightYear:ui.ry}:{})}); });
  const acts={
    cmp:doCompare, cmpx:()=>setCompare(null), swap:()=>{ [ui.left,ui.right]=[ui.right,ui.left]; ui.ry=''; cmp?doCompare():render(); }, stop:()=>abort&&abort.abort(),
    chart:run('chart',async()=>{ ui.busy='chart'; render();
      try{ const s=scenOf(ui.layer), many=s&&(ui.kind==='scenario-bars'||ui.kind==='timeseries'&&ui.all), b=D.map.getBounds();
        await openChart({kind:ui.kind,layers:many?family(s.family).map(x=>x.id):[ui.layer],showUncertainty:ui.band, ...(ui.year&&ui.kind!=='timeseries'?{year:+ui.year}:{}),
          geometry:ui.area==='point'?{type:'Point',coordinates:D.lastClick}:boxGeom(ui.area==='box'?ui.box:ui.area==='view'?[b.getWest(),b.getSouth(),b.getEast(),b.getNorth()]:D.studyBbox)});
      }finally{ ui.busy=''; render(); } }),
    png:run('exp',async()=>save(await exportImage({includeLegend:true}),'bddt-map.png')),
    anim:run('exp',async()=>{ ui.busy='anim'; abort=new AbortController(); render(); const y=yearly().length;
      try{ const f=ui.fmt, blob=await exportAnimation({format:f,stepMs:+ui.fps,signal:abort.signal,time:y?{start:`${ui.from}-01-01`,end:`${ui.to}-12-31`}:{start:ui.from,end:ui.to},
          onProgress:p=>{ const el=document.getElementById('anProg'); if(el) el.innerHTML=`<div class="an-pg"><i style="width:${Math.round(p*100)}%"></i></div>`; }});
        save(blob,`bddt-animation.${f}`); say('exp',`Saved bddt-animation.${f} (${(blob.size/1e6).toFixed(1)} MB)`);
      }finally{ ui.busy=''; abort=null; render(); } })};
  body.addEventListener('click',e=>{
    const b=e.target.closest('button'); if(!b) return;
    if(b.dataset.sc){ const [f,k]=b.dataset.sc.split('|'); run('sc',()=>setScenario(f,k))(); }
    else if(b.dataset.cm){ ui.mode=b.dataset.cm; cmp?doCompare():render(); }
    else if(b.dataset.a) acts[b.dataset.a]();
  });
  const btn=document.getElementById('anBtn');
  const open=on=>{ panel.classList.toggle('closed',!on); btn.classList.toggle('on',on); btn.setAttribute('aria-expanded',String(on)); if(on){ D.closeOtherPanels(); draw(); } };
  btn.onclick=()=>open(panel.classList.contains('closed'));
  document.getElementById('anClose').onclick=()=>open(false);

  const mount=()=>{ const cc=mapEl.querySelector('.maplibregl-canvas-container'); cc.after(wrap,bar,tagL,tagR); };
  if(mapEl.querySelector('.maplibregl-canvas-container')) mount();
  return {
    setCompare, getCompare:()=>cmp&&{...cmp}, openChart, closeChart, getCharts:()=>[...charts.values()].map(c=>c.req),
    setScenario, setUncertainty, hidesLegend, diffLegend, uqOn, uqUrl, uqLegend, exportImage, exportAnimation, open,
    clearCharts(){ charts.clear(); render(); },
    // Every layer change, rebuild and time step ends here.
    layersChanged(){ if(exporting){ syncCompare(); return; } clearTimeout(cmpT); cmpT=setTimeout(()=>{ syncCompare(); render(); },40); },
    drawEnded(){ if(panel.classList.contains('drawing')){ panel.classList.remove('drawing'); render(); } },
  };
}
