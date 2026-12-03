
// Home page: the Americas on a canvas with today's flashes and live zones, a looping
// "sleeping fire" story (strike -> smouldering ember -> flare-up), counters that count up,
// and blocks that slide in while you scroll. prefers-reduced-motion: one still picture, no motion.
(function(){
const cv=document.getElementById('hc'),cx=cv.getContext('2d'),RM=matchMedia('(prefers-reduced-motion:reduce)').matches;
const L=HD.land.map(unpack),K=Math.cos(20*Math.PI/180);let W,H,s,ox,oy,bg,live=[],qi=0,onScreen=true,looping=false;
document.querySelectorAll('.ctr b').forEach((b,i)=>{b.dataset.v=HD.n[i]});
const fmt=v=>Math.round(v).toLocaleString(ST.lang==='uk'?'uk-UA':'en-US');
const P=(lat,lon)=>[ox+(lon+170)*K*s,oy+(72-lat)*s];

// --- the map: drawn once per size into `bg`, then copied every frame ---
function size(){const r=cv.getBoundingClientRect(),d=devicePixelRatio||1;W=r.width;H=r.height;cv.width=W*d;cv.height=H*d;
 cx.setTransform(d,0,0,d,0,0);const top=H*.04,hh=H*(W<700?.62:.9);s=Math.min((W-24)/(140*K),hh/128);
 ox=(W-140*K*s)/2;oy=top;bg=document.createElement('canvas');bg.width=cv.width;bg.height=cv.height;const g=bg.getContext('2d');
 g.setTransform(d,0,0,d,0,0);g.fillStyle='rgba(79,209,255,.06)';g.strokeStyle='rgba(79,209,255,.42)';g.lineWidth=.8;
 for(const r of L){g.beginPath();r.forEach(([x,y],i)=>{const[p,q]=P(y,x);i?g.lineTo(p,q):g.moveTo(p,q)});g.closePath();g.fill();g.stroke()}
 g.fillStyle='rgba(79,209,255,.18)';for(const[a,b]of HD.fl){const[p,q]=P(a,b);g.fillRect(p-.6,q-.6,1.2,1.2)}}

// --- the story of a sleeping fire, at the strongest live zones (or known lightning-fire country) ---
const SPOTS=HD.zones.length?HD.zones.slice().sort((a,b)=>b[2]-a[2]).slice(0,4).map(z=>[z[0],z[1]])
 :[[44.3,-121.7],[53.5,-121],[39.6,-120.4],[61,-125]];
const CYCLE=7000,FLAME=new Path2D('M12 2c.9 4 6 6.2 6 12a6 6 0 0 1-12 0c0-3 1.7-4.8 2.6-7.2 1.6 1.1 2.6 2.7 2.6 4.7 1.3-2.6 1.6-5.6.8-9.5z'),
 CORE=new Path2D('M12 12.5c.7 1.8 2.6 2.8 2.6 5a2.6 2.6 0 0 1-5.2 0c0-1.4.8-2.2 1.2-3.3.6.5 1 1.2 1 2 .6-1.2.7-2.3.4-3.7z');
const rnd=n=>{const x=Math.sin(n*99.13)*43758.55;return x-Math.floor(x)};      // seeded: the same bolt for one whole cycle
// A real-looking bolt: split the line again and again, pushing each middle point aside
// (midpoint displacement), plus a few thinner branches that die out before the ground.
function jag(seed,x0,y0,x1,y1,gens){let p=[[x0,y0],[x1,y1]],off=Math.hypot(x1-x0,y1-y0)*.22,k=0;
 for(let g=0;g<gens;g++){const q=[p[0]];for(let i=0;i<p.length-1;i++){const[a,b]=p[i],[c,d]=p[i+1];
  q.push([(a+c)/2+(rnd(seed+k++)-.5)*off,(b+d)/2+(rnd(seed+k++)-.5)*off*.3]);q.push(p[i+1])}p=q;off*=.52}return p}
let BOLT={n:-1};
function makeBolt(n,x,y){const top=Math.max(-10,y-H*.42),x0=x+(rnd(n*7)-.5)*H*.12,main=jag(n*131,x0,top,x,y,6),br=[];
 for(let b=0;b<3;b++){const i=Math.floor(main.length*(.18+.22*b+.1*rnd(n*3+b))),[a,c]=main[i],side=rnd(n*5+b)<.5?-1:1,len=(y-c)*(.35+.25*rnd(n*9+b));
  br.push(jag(n*977+b*53,a,c,a+side*len*(.5+.4*rnd(n+b)),c+len,4))}
 return{n,main,br}}
function stroke(pts,upto,w,a){if(a<=0)return;const m=Math.max(2,Math.floor(pts.length*upto));
 const path=()=>{cx.beginPath();cx.moveTo(...pts[0]);for(let i=1;i<m;i++)cx.lineTo(...pts[i])};
 cx.lineJoin=cx.lineCap='round';
 path();cx.strokeStyle=`rgba(79,209,255,${.3*a})`;cx.lineWidth=16*w;cx.shadowColor='#4FD1FF';cx.shadowBlur=30;cx.stroke();
 path();cx.strokeStyle=`rgba(190,235,255,${.85*a})`;cx.lineWidth=5*w;cx.shadowBlur=12;cx.stroke();
 path();cx.strokeStyle=`rgba(255,255,255,${a})`;cx.lineWidth=2.2*w;cx.shadowBlur=0;cx.stroke()}
// brightness of the strike in time: a thin leader creeps down, then the bright return stroke flickers 3 times
const flick=s=>s<.14?0:s<.22?1:s<.28?.25:s<.38?.95:s<.44?.2:s<.52?.75:Math.max(0,.75*(1-(s-.52)/.38));
function strike(n,sec,x,y){if(BOLT.n!==n)BOLT=makeBolt(n,x,y);
 if(sec<.14){stroke(BOLT.main,sec/.14,.45,.55);return}
 const a=flick(sec);
 cx.fillStyle=`rgba(190,225,255,${.13*a})`;cx.fillRect(-20,-20,W+40,H+40);          // the whole sky lights up
 BOLT.br.forEach(b=>stroke(b,1,.55,a*.8));stroke(BOLT.main,1,1,a);
 const r=10+26*a,g=cx.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,`rgba(255,255,255,${.95*a})`);
 g.addColorStop(.4,`rgba(150,220,255,${.5*a})`);g.addColorStop(1,'rgba(79,209,255,0)');cx.fillStyle=g;cx.beginPath();cx.arc(x,y,r,0,7);cx.fill();
 if(sec>.2){const k=Math.min(1,(sec-.2)/.7);cx.strokeStyle=`rgba(79,209,255,${.6*(1-k)})`;cx.lineWidth=1.5;cx.beginPath();cx.arc(x,y,6+30*k,0,7);cx.stroke()}}
function caption(x,y,text,a){cx.globalAlpha=a;cx.font='600 13px "IBM Plex Mono",ui-monospace,monospace';
 const w=cx.measureText(text).width,right=x+14+w>W-8,tx=right?x-14-w:x+14;
 cx.fillStyle='rgba(7,10,18,.75)';cx.fillRect(tx-5,y-26,w+10,20);cx.fillStyle='#E8EDF5';cx.fillText(text,tx,y-11);cx.globalAlpha=1}
function story(t){
 const n=Math.floor(t/CYCLE),sec=(t%CYCLE)/1000,[x,y]=P(...SPOTS[n%SPOTS.length]);
 const fade=sec>6.3?Math.max(0,1-(sec-6.3)/.7):1;
 if(sec<.9){                                    // 1. the strike
  strike(n,sec,x,y);caption(x,y,T('hs1')+' · 0 '+T('hs_h'),Math.min(1,sec/.2))}
 else if(sec<4.2){                               // 2. it sleeps: a small ember breathes for "days"
  const b=.5+.5*Math.sin(sec*4.2),r=3+b*1.6,g=cx.createRadialGradient(x,y,0,x,y,r*4);
  g.addColorStop(0,`rgba(255,122,26,${.55+.4*b})`);g.addColorStop(1,'rgba(255,122,26,0)');cx.fillStyle=g;cx.beginPath();cx.arc(x,y,r*4,0,7);cx.fill();
  cx.fillStyle='#FFB070';cx.beginPath();cx.arc(x,y,r*.6,0,7);cx.fill();
  const hours=Math.round((sec-.9)/(4.2-.9)*48/6)*6;                       // 0 -> 48 h in steps of 6 h
  caption(x,y,T('hs2')+' · '+hours+' '+T('hs_h'),1)}
 else{                                           // 3. days later it flares up
  const grow=Math.min(1,(sec-4.2)/.6),fl=1+.06*Math.sin(sec*23)+.04*Math.sin(sec*37),sc=(.6+1.1*grow)*fl;
  const g=cx.createRadialGradient(x,y-8*sc,0,x,y-8*sc,34*sc);g.addColorStop(0,`rgba(255,122,26,${.5*fade})`);g.addColorStop(1,'rgba(255,122,26,0)');
  cx.fillStyle=g;cx.beginPath();cx.arc(x,y-8*sc,34*sc,0,7);cx.fill();
  cx.save();cx.globalAlpha=fade;cx.translate(x-12*sc,y-21*sc);cx.scale(sc,sc);cx.fillStyle='#ff6b1a';cx.fill(FLAME);cx.fillStyle='#ffd43b';cx.fill(CORE);cx.restore();
  caption(x,y-14*sc,T('hs3')+' · 72 '+T('hs_h'),fade)}}

// --- one frame: slow drift of the whole map, glowing zones, today's flashes, the story ---
function frame(t){if(!W||!H||!bg.width){if(!RM&&onScreen)requestAnimationFrame(frame);else looping=false;return}
 cx.clearRect(0,0,W,H);cx.save();
 if(!RM)cx.translate(Math.sin(t/11000)*7,Math.cos(t/13000)*4);
 cx.drawImage(bg,0,0,W,H);
 for(const[a,b,lv]of HD.zones){const[p,q]=P(a,b),r=5+lv*2+Math.sin(t/500+a)*2;const g=cx.createRadialGradient(p,q,0,p,q,r*3);
  g.addColorStop(0,'rgba(255,122,26,.9)');g.addColorStop(1,'rgba(255,122,26,0)');cx.fillStyle=g;cx.beginPath();cx.arc(p,q,r*3,0,7);cx.fill()}
 if(!RM){
  if(HD.fl.length&&(!live.length||t-live[live.length-1].t>90)){const f=HD.fl[qi++%HD.fl.length];live.push({p:P(f[0],f[1]),t})}
  live=live.filter(o=>t-o.t<1400);
  for(const o of live){const k=(t-o.t)/1400,[p,q]=o.p;cx.strokeStyle=`rgba(79,209,255,${1-k})`;cx.lineWidth=1.5;cx.beginPath();cx.arc(p,q,3+k*22,0,7);cx.stroke();
   if(k<.15){cx.fillStyle='#fff';cx.shadowColor='#4FD1FF';cx.shadowBlur=14;cx.beginPath();cx.arc(p,q,2.6,0,7);cx.fill();cx.shadowBlur=0}}
  story(t)}
 cx.restore();
 if(!RM&&onScreen)requestAnimationFrame(frame);else looping=false}
function start(){if(!looping&&!RM){looping=true;requestAnimationFrame(frame)}}

// --- numbers count up from 0 to their value, keeping the page's own spelling at the end ---
function countUp(el,ms){const txt=el.textContent,m=txt.match(/\d[\d\s\u00a0,.]*/);if(!m)return;
 const uk=ST.lang==='uk',raw=m[0].trim(),dec=uk?',':'.',grp=uk?/[\s\u00a0]/g:/,/g;
 const num=parseFloat(raw.replace(grp,'').replace(dec,'.'));if(!isFinite(num))return;
 const d=(raw.split(dec)[1]||'').replace(/\D/g,'').length,loc=uk?'uk-UA':'en-US',t0=performance.now();
 (function up(t){const k=Math.min(1,(t-t0)/ms),e=1-Math.pow(1-k,3);
  el.textContent=k<1?txt.replace(m[0].trim(),(num*e).toLocaleString(loc,{minimumFractionDigits:d,maximumFractionDigits:d})):txt;
  if(k<1)requestAnimationFrame(up)})(t0)}

size();const resized=()=>{size();if(RM)frame(0)};
'ResizeObserver'in window?new ResizeObserver(resized).observe(cv):addEventListener('resize',resized);
if(RM){frame(0);document.querySelectorAll('.ctr b').forEach(b=>b.textContent=fmt(+b.dataset.v))}
else{start();const t0=performance.now();(function up(t){const k=Math.min(1,(t-t0)/1800),e=1-Math.pow(1-k,3);
 document.querySelectorAll('.ctr b').forEach(b=>b.textContent=fmt(+b.dataset.v*e));if(k<1)requestAnimationFrame(up)})(t0);
 // stop drawing while the first screen is scrolled away (saves the phone's battery)
 if('IntersectionObserver'in window)new IntersectionObserver(es=>{onScreen=es[0].isIntersecting;if(onScreen)start()}).observe(cv)}

// --- blocks slide in while you scroll; their cards follow one after another; numbers count up ---
document.querySelectorAll('.rv').forEach(sec=>sec.querySelectorAll('.nums>div,.anim>li,.who>div,.how>li').forEach((c,i)=>c.style.setProperty('--i',i)));
const io='IntersectionObserver'in window&&!RM?new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');
 e.target.querySelectorAll('.nums b').forEach(b=>countUp(b,1400));io.unobserve(e.target)}}),{threshold:.12}):null;
document.querySelectorAll('.rv').forEach(e=>io?io.observe(e):e.classList.add('in'));
})();
