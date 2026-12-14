// A small animated-GIF encoder (GIF89a): one median-cut palette per frame, LZW, no dithering.
// encodeGif([{data: Uint8ClampedArray RGBA, width, height}], delayMs) → Blob
export function encodeGif(frames,delayMs){
  const {width:w,height:h}=frames[0], out=[];
  const b=(...x)=>out.push(Uint8Array.from(x)), u16=n=>[n&255,n>>8&255];
  out.push(new TextEncoder().encode('GIF89a'));
  b(...u16(w),...u16(h),0x70,0,0);
  out.push(Uint8Array.from([0x21,0xff,11]),new TextEncoder().encode('NETSCAPE2.0'),Uint8Array.from([3,1,0,0,0]));
  const cs=Math.max(2,Math.round(delayMs/10));
  for(const f of frames){
    const {pal,idx}=quantize(f.data);
    b(0x21,0xf9,4,4,...u16(cs),0,0);
    b(0x2c,0,0,0,0,...u16(w),...u16(h),0x87);          // local colour table, 256 entries
    out.push(pal); b(8); lzw(idx,out); b(0);
  }
  b(0x3b);
  return new Blob(out,{type:'image/gif'});
}
// Colours are binned to 5 bits a channel, the bins split at the median of their longest side.
export function quantize(px){
  const N=32768, cnt=new Uint32Array(N), sr=new Float64Array(N), sg=new Float64Array(N), sb=new Float64Array(N);
  const key=i=>(px[i]>>3)<<10|(px[i+1]>>3)<<5|px[i+2]>>3;
  for(let i=0;i<px.length;i+=4){ const k=key(i); cnt[k]++; sr[k]+=px[i]; sg[k]+=px[i+1]; sb[k]+=px[i+2]; }
  const bins=[]; for(let k=0;k<N;k++) if(cnt[k]) bins.push(k);
  const ch=(k,c)=>k>>(10-5*c)&31;
  const box=a=>{ let best=0,side=0,n=0;
    for(let c=0;c<3;c++){ let lo=31,hi=0; for(const k of a){ const v=ch(k,c); if(v<lo) lo=v; if(v>hi) hi=v; } if(hi-lo>best){ best=hi-lo; side=c; } }
    for(const k of a) n+=cnt[k];
    return {a,side,best,score:best*Math.sqrt(n)}; };
  const boxes=[box(bins)];
  while(boxes.length<256){
    let m=-1; boxes.forEach((x,i)=>{ if(x.best>0&&(m<0||x.score>boxes[m].score)) m=i; });
    if(m<0) break;
    const {a,side}=boxes[m]; a.sort((p,q)=>ch(p,side)-ch(q,side));
    let tot=0, run=0, cut=0; for(const k of a) tot+=cnt[k];
    while(cut<a.length-1&&(run+=cnt[a[cut]])<tot/2) cut++;
    cut=Math.min(a.length-1,Math.max(1,cut));
    boxes.splice(m,1,box(a.slice(0,cut)),box(a.slice(cut)));
  }
  const pal=new Uint8Array(768), lut=new Uint8Array(N);
  boxes.forEach(({a},i)=>{ let n=0,r=0,g=0,bl=0;
    for(const k of a){ n+=cnt[k]; r+=sr[k]; g+=sg[k]; bl+=sb[k]; lut[k]=i; }
    pal[i*3]=r/n; pal[i*3+1]=g/n; pal[i*3+2]=bl/n; });
  const idx=new Uint8Array(px.length/4);
  for(let i=0,j=0;i<px.length;i+=4,j++) idx[j]=lut[key(i)];
  return {pal,idx};
}
function lzw(idx,out){
  const CLEAR=256, END=257; let size=9, next=258, dict=new Map(), acc=0, bits=0, block=[];
  const put=c=>{ acc|=c<<bits; bits+=size; while(bits>=8){ block.push(acc&255); acc>>>=8; bits-=8; if(block.length===255) flush(); } };
  const flush=()=>{ if(block.length){ out.push(Uint8Array.from([block.length,...block])); block=[]; } };
  put(CLEAR); let cur=idx[0];
  for(let i=1;i<idx.length;i++){
    const k=cur<<8|idx[i], hit=dict.get(k);
    if(hit!==undefined){ cur=hit; continue; }
    put(cur);
    if(next===4096){ put(CLEAR); dict=new Map(); size=9; next=258; }
    else{ if(next===1<<size) size++; dict.set(k,next++); }
    cur=idx[i];
  }
  put(cur); put(END); if(bits) block.push(acc&255); flush();
}
