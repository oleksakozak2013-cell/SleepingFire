
(function(){
const cv=document.getElementById('hc'),cx=cv.getContext('2d'),RM=matchMedia('(prefers-reduced-motion:reduce)').matches;
const L=HD.land.map(unpack),K=Math.cos(20*Math.PI/180);let W,H,s,ox,oy,bg,live=[],qi=0;
document.querySelectorAll('.ctr b').forEach((b,i)=>{b.dataset.v=HD.n[i]});
const fmt=v=>Math.round(v).toLocaleString(ST.lang==='uk'?'uk-UA':'en-US');
const P=(lat,lon)=>[ox+(lon+170)*K*s,oy+(72-lat)*s];
function size(){const r=cv.getBoundingClientRect(),d=devicePixelRatio||1;W=r.width;H=r.height;cv.width=W*d;cv.height=H*d;
 cx.setTransform(d,0,0,d,0,0);const top=H*.04,hh=H*(W<700?.62:.9);s=Math.min((W-24)/(140*K),hh/128);
 ox=(W-140*K*s)/2;oy=top;bg=document.createElement('canvas');bg.width=cv.width;bg.height=cv.height;const g=bg.getContext('2d');
 g.setTransform(d,0,0,d,0,0);g.fillStyle='rgba(79,209,255,.06)';g.strokeStyle='rgba(79,209,255,.42)';g.lineWidth=.8;
 for(const r of L){g.beginPath();r.forEach(([x,y],i)=>{const[p,q]=P(y,x);i?g.lineTo(p,q):g.moveTo(p,q)});g.closePath();g.fill();g.stroke()}
 g.fillStyle='rgba(79,209,255,.18)';for(const[a,b]of HD.fl){const[p,q]=P(a,b);g.fillRect(p-.6,q-.6,1.2,1.2)}}
function frame(t){cx.clearRect(0,0,W,H);cx.drawImage(bg,0,0,W,H);
 for(const[a,b,lv]of HD.zones){const[p,q]=P(a,b),r=5+lv*2+Math.sin(t/500+a)*2;const g=cx.createRadialGradient(p,q,0,p,q,r*3);
  g.addColorStop(0,'rgba(255,122,26,.9)');g.addColorStop(1,'rgba(255,122,26,0)');cx.fillStyle=g;cx.beginPath();cx.arc(p,q,r*3,0,7);cx.fill()}
 if(HD.fl.length&&(!live.length||t-live[live.length-1].t>90)){const f=HD.fl[qi++%HD.fl.length];live.push({p:P(f[0],f[1]),t})}
 live=live.filter(o=>t-o.t<1400);
 for(const o of live){const k=(t-o.t)/1400,[p,q]=o.p;cx.strokeStyle=`rgba(79,209,255,${1-k})`;cx.lineWidth=1.5;cx.beginPath();cx.arc(p,q,3+k*22,0,7);cx.stroke();
  if(k<.15){cx.fillStyle='#fff';cx.shadowColor='#4FD1FF';cx.shadowBlur=14;cx.beginPath();cx.arc(p,q,2.6,0,7);cx.fill();cx.shadowBlur=0}}
 if(!RM)requestAnimationFrame(frame)}
size();addEventListener('resize',()=>{size();if(RM)frame(0)});
if(RM){frame(0);document.querySelectorAll('.ctr b').forEach(b=>b.textContent=fmt(+b.dataset.v))}
else{requestAnimationFrame(frame);const t0=performance.now();(function up(t){const k=Math.min(1,(t-t0)/1800),e=1-Math.pow(1-k,3);
 document.querySelectorAll('.ctr b').forEach(b=>b.textContent=fmt(+b.dataset.v*e));if(k<1)requestAnimationFrame(up)})(t0)}
const io='IntersectionObserver'in window&&!RM?new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{threshold:.12}):null;
document.querySelectorAll('.rv').forEach(e=>io?io.observe(e):e.classList.add('in'));
})();
