
const COL={1:'#fcc419',2:'#fd7e14',4:'#e03131',8:'#7c0a0a'},LV=[2,4,8];
const FK={sleeping:{c:'#5c0000',r:6,ring:'#ff922b'},quick:{c:'#6c6c6c',r:4.5,ring:'#fff'},no_strike:{c:'#fff',r:4,ring:'#444'}};
const imp=ST.units==='imperial',loc=ST.lang==='uk'?'uk-UA':'en-US';
const UK=ST.lang==='uk',un=(e,u)=>' '+(UK?u:e),nf=(v,d)=>v.toLocaleString(loc,{maximumFractionDigits:d,minimumFractionDigits:d});
const U={t:c=>imp?Math.round(c*9/5+32)+'°F':Math.round(c)+'°C',mm:m=>imp?nf(m/25.4,2)+un('in','дюйм'):nf(m,1)+un('mm','мм'),
 m:v=>imp?nf(v*3.281,0)+un('ft','фт'):nf(v,0)+un('m','м'),
 a:v=>imp?nf(v*.3861,0)+un('mi²','миль²'):nf(v,0)+un('km²','км²'),
 ac:v=>v==null?'—':imp?nf(v,1)+un('acres','акрів'):nf(v*.4047,1)+un('ha','га'),
 d:s=>new Date(s.endsWith('Z')||s.includes('+')?s:s+'Z').toLocaleString(loc,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'UTC'})+' UTC',
 dur:h=>h>=36?nf(h/24,1)+' '+T('days'):nf(h,1)+' '+T('hours')};
const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
// Олекса 11.11: «плавна зміна розміру, плавне малювання, як Google Maps». MapLibre (WebGL): зум безперервний,
// кожен кадр малює відеокарта — без перемальовування стрибком після зуму, значки не зникають і не з'являються.
// Зум тут на 1 менший, ніж був у Leaflet (плитка 512 px): Leaflet 6 = MapLibre 5.
const map=new maplibregl.Map({container:'map',center:[-121.5,41.6],zoom:5,minZoom:1,maxZoom:13,attributionControl:false,
 dragRotate:false,pitchWithRotate:false,touchPitch:false,
 style:{version:8,sources:{},layers:[{id:'sea',type:'background',paint:{'background-color':css('--sea')}}]}});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-left');
// Розмір кіл і ліній росте з масштабом плавно (а не стрибком на цілих рівнях).
const R=r=>['interpolate',['linear'],['zoom'],1,typeof r==='number'?r*.75:['*',.75,r],5,r,11,typeof r==='number'?r*1.9:['*',1.9,r]];
const FC=f=>({type:'FeatureCollection',features:f||[]}),PT=(lat,lon,p)=>({type:'Feature',geometry:{type:'Point',coordinates:[lon,lat]},properties:p||{}});
let READY=false,ANIMON=false;
const FIRE_SVG=`<svg viewBox='0 0 24 24'><path fill='#ff6b1a' d='M12 2c.9 4 6 6.2 6 12a6 6 0 0 1-12 0c0-3 1.7-4.8 2.6-7.2 1.6 1.1 2.6 2.7 2.6 4.7 1.3-2.6 1.6-5.6.8-9.5z'/><path fill='#ffd43b' d='M12 12.5c.7 1.8 2.6 2.8 2.6 5a2.6 2.6 0 0 1-5.2 0c0-1.4.8-2.2 1.2-3.3.6.5 1 1.2 1 2 .6-1.2.7-2.3.4-3.7z'/></svg>`,BOLT_SVG=`<svg viewBox='0 0 24 24'><path fill='#ffd43b' stroke='#7a5a00' stroke-width='.8' stroke-linejoin='round' d='M13.5 1.5 4 13.5h6.5L9 22.5l10-13h-6.8z'/></svg>`;
let cur=ST.start in DATA?ST.start:'live',groups={};
function inRing(x,y,r){let o=false;for(let i=0,j=r.length-1;i<r.length;j=i++){const[xi,yi]=r[i],[xj,yj]=r[j];
 if((yi>y)!=(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)o=!o}return o}
const inZone=(lon,lat,z)=>inRing(lon,lat,z.geometry.coordinates[0])&&!z.geometry.coordinates.slice(1).some(h=>inRing(lon,lat,h));
const ll2=(a,b)=>Math.abs(a).toFixed(2)+'°'+(a<0?'S':'N')+' '+Math.abs(b).toFixed(2)+'°'+(b<0?'W':'E');
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.getElementById('sheet').style.display='none'});
const tr=(k,v)=>`<tr><td>${T(k)}</td><td>${v}</td></tr>`;
function cellRows(lat,lng){const c=DATA[cur].cells[Math.floor(lng*10)+','+Math.floor(lat*10)];
 if(!c)return null;const[n,f,h,rn,t,e,l,k]=c;
 return (k===0?`<tr><td colspan="2" class="exp">⚠ ${T('exp')}</td></tr>`:'')+(c[8]===0?`<tr><td colspan="2" class="exp">⚠ ${T('no_w')}</td></tr>`:'')+tr('flashes',n)+tr('p_sleep',nf(h,2)+'%')+tr('p_fire',nf(f,1)+'%')+tr('rain',U.mm(rn))+tr('heat',U.t(t))+tr('elev',U.m(e))+tr('last',U.d(l))}
const now=()=>cur==='demo'?new Date(DATA.demo.stats.window_end).getTime():Date.now();
const pd=l=>new Date(l.endsWith('Z')||l.includes('+')?l:l+'Z');
function agoTxt(l){const h=(now()-pd(l))/36e5;return h>=0?` · ${U.dur(Math.round(h))} ${T('ago')}`:''}
function watchTxt(l){const e=new Date(pd(l).getTime()+72*36e5),open=e.getTime()>now();
 return U.d(e.toISOString().slice(0,16))+`<br><small class="${open?'warn':'ok'}">${T(open?'w_open':'w_closed')}</small>`}
function acts(lat,lon,hash){const q=lat.toFixed(4)+','+lon.toFixed(4);
 return `<div class="acts"><a href="https://www.google.com/maps/search/?api=1&query=${q}" target="_blank" rel="noopener">📍 ${T('gmaps')}</a>
 <button onclick="cp('${q}')">📋 ${T('copy')}</button><button onclick="cp(location.href.split('#')[0]+'#ds='+cur+'&${hash}')">🔗 ${T('share')}</button></div>`}
function cp(t){(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(()=>toast(T('copied'))).catch(()=>prompt('',t))}
function toast(t){let e=document.getElementById('tst');if(!e){e=document.createElement('div');e.id='tst';e.className='toast';document.body.appendChild(e)}
 e.textContent=t;e.classList.add('show');setTimeout(()=>e.classList.remove('show'),1200)}
function topZones(){return DATA[cur].zones.features.filter(z=>z.properties.level>=2)
 .sort((a,b)=>b.properties.risk_max-a.properties.risk_max||b.properties.flashes-a.properties.flashes).slice(0,25)}
function dl(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;
 document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},500)}
function exportGPX(){const z=topZones();dl('sleeping-fire-'+cur+'.gpx','<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="Sleeping Fire" xmlns="http://www.topografix.com/GPX/1/1">\n'+
 z.map((f,i)=>{const p=f.properties;return `<wpt lat="${p.peak[0]}" lon="${p.peak[1]}"><name>${i+1}. Zone ${p.id} x${p.risk_max}</name><desc>level x${p.level}, ${p.area_km2} km2, ${p.flashes} flashes, last strike ${p.last}</desc></wpt>`}).join('\n')+'\n</gpx>','application/gpx+xml')}
function exportCSV(){const z=topZones();dl('sleeping-fire-'+cur+'.csv','rank,zone,level,risk_x_avg,lat,lon,area_km2,flashes,sleep_chance_pct,last_strike_utc,watch_until_utc\n'+
 z.map((f,i)=>{const p=f.properties;return [i+1,p.id,p.level,p.risk_max,p.peak[0],p.peak[1],p.area_km2,p.flashes,p.sleep_p,p.last,new Date(pd(p.last).getTime()+72*36e5).toISOString()].join(',')}).join('\n'),'text/csv')}
function topCard(){const z=topZones();let h=`<h3>🎯 ${T('top')}</h3><div class="sub">${T('top_s')}</div>`;
 if(!z.length)h+=`<p>${T('none_top')}</p>`;
 z.forEach((f,i)=>{const p=f.properties;h+=`<div class="row" onclick="goZone(${p.id})"><b class="n">${i+1}</b><span class="pill" style="background:${COL[p.level]}">×${nf(p.risk_max,1)}</span>
  <div class="m"><b>${T('zone')} #${p.id}</b>${p.trained===false||p.weather===false?` ⚠`:''} · ${U.a(p.area_km2)}<br>${ll2(p.peak[0],p.peak[1])} · ${U.d(p.last)}</div></div>`});
 if(z.length)h+=`<div class="acts"><button onclick="exportGPX()">⬇ ${T('gpx')}</button><button onclick="exportCSV()">⬇ ${T('csv')}</button></div>`;sheet(h)}
function goZone(id){const z=DATA[cur].zones.features.find(f=>f.properties.id===id);if(z)showZone(z)}
// A shared zone link is z=lat,lng,level of the peak: the id is only a rank and moves with every update.
// Order: same peak and level (smoothing can leave a peak just outside its outline), then the same level
// around that point, then the strongest zone around it. Zones are nested, so the point alone is not enough.
// No zone there any more: show the spot. An old z=<number> link opens nothing rather than a wrong zone.
const zoneHash=p=>markHash('z',p.peak)+','+p.level;
function openZoneLink(v){const m=/^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?),(\d+)$/.exec(v||'');if(!m)return;
 const lat=+m[1],lng=+m[2],L=+m[3];if(Math.abs(lat)>85||Math.abs(lng)>180)return;
 const F=DATA[cur].zones.features,around=F.filter(f=>inZone(lng,lat,f)).sort((a,b)=>b.properties.level-a.properties.level);
 const z=F.find(({properties:p})=>p.level===L&&samePt(p.peak,lat,lng))||around.find(f=>f.properties.level===L)||around[0];
 if(z)showZone(z);else goSpot(lat,lng)}
function showZone(z){
 const c=z.geometry.coordinates.flat(Infinity);let a=[180,90,-180,-90];
 for(let i=0;i<c.length;i+=2)a=[Math.min(a[0],c[i]),Math.min(a[1],c[i+1]),Math.max(a[2],c[i]),Math.max(a[3],c[i+1])];
 map.fitBounds([[a[0],a[1]],[a[2],a[3]]],{maxZoom:8,padding:{top:30,left:20,right:20,bottom:Math.round(innerHeight*.4)}});zoneCard(z,{lat:z.properties.peak[0],lng:z.properties.peak[1]})}
function spotCard(ll){const c=cellRows(ll.lat,ll.lng);sheet(`<h3>${T('spot')}</h3><div class="sub">${ll2(ll.lat,ll.lng)}</div>`+(c?`<table>${c}</table>`:`<p>${T('nothing')}</p>`))}
// A shared marker link carries coordinates, not a list index: indexes move with every data update.
// c = a fire from the caught log (any sighting of that place), f = a NASA fire. If the marker is gone,
// show the spot; a fire link waits for the hourly server list, which can arrive after the first draw.
let WAITF=null;
const samePt=(p,lat,lng)=>Math.abs(p[0]-lat)<.0001&&Math.abs(p[1]-lng)<.0001;
const markHash=(k,p)=>k+'='+p[0].toFixed(4)+','+p[1].toFixed(4);
function goMark(k,v){const m=/^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$/.exec(v||'');if(!m)return;
 const lat=+m[1],lng=+m[2];if(Math.abs(lat)>85||Math.abs(lng)>180)return;
 const same=p=>samePt(p,lat,lng);
 const i=k==='c'?CPLACE.findIndex(g=>g.some(same)):(DATA[cur].active||[]).findIndex(same);
 moveTo(lat,lng);
 WAITF=null;if(i>=0){(k==='c'?CCARD:ACARD)[i]();return}
 if(k==='f')WAITF=v;
 pinSpot(lat,lng)}
function moveTo(lat,lng){map.jumpTo({center:[lng,lat],zoom:8});map.panBy([0,Math.round(innerHeight*.2)],{duration:0})}
function pinSpot(lat,lng){src('pin',FC([PT(lat,lng)]));spotCard({lat:lat,lng:lng})}
function goSpot(lat,lng){moveTo(lat,lng);pinSpot(lat,lng)}
function sheet(h){const s=document.getElementById('sheet');s.innerHTML=`<button class="x" onclick="this.parentNode.style.display='none'" aria-label="close">✕</button>`+h;s.style.display='block'}
function thinTxt(la,lo){const r=THIN.find(t=>lo>=t[0][0]&&lo<t[0][2]&&la>=t[0][1]&&la<t[0][3]);
 if(r&&r[1]===-1)return `<div class="exp">⚠ ${T('sat_w')}</div>`;   // learned from satellite fire marks (Mexico)
 return r&&r[1]!=null&&!r[2]?`<div class="exp">⚠ ${T('thin').replace('{n}',r[1]).replace('{f}',plural(r[1],T('thin_f')))}</div>`:''}
// Word form for a count: 'one|other' (en) or 'one|few|many' (uk: 1, 21 / 2-4, 22-24 / 5-20, 11-14).
function plural(n,forms){const f=forms.split('|');if(f.length<3)return f[n===1?0:1];const t=n%10,h=n%100;
 return f[t===1&&h!==11?0:t>=2&&t<=4&&(h<12||h>14)?1:2]}
function zoneCard(z,ll){const p=z.properties,F=DATA[cur].fires||[];
 const inside=F.filter(f=>inZone(f.lon,f.lat,z)),cnt=k=>inside.filter(f=>f.kind===k).length;
 let h=`<h3>${T('zone')} #${p.id} <span class="pill" style="background:${COL[p.level]}">${T('lv'+p.level)}</span></h3>
 <div class="sub">${ll2(p.peak[0],p.peak[1])}</div>${p.why&&p.why.length?`<div class="sub why">${T('why')}: ${p.why.map((k,i)=>T('w_'+k)+(p.why_push&&p.why_push[i]!=null?' <b>+'+nf(p.why_push[i],2)+'</b>':'')).join(' · ')}</div>${p.why_push&&p.why_push.length?`<div class="sub hint">${T('why_h')}</div>`:''}`:''}${p.mountain?`<div class="sub hint">⛰ ${T('mount')}</div>`:''}${p.trained===false?`<div class="exp">⚠ ${T('exp')}</div>`:''}${p.weather===false?`<div class="exp">⚠ ${T('no_w')}</div>`:''}${thinTxt(p.peak[0],p.peak[1])}${acts(p.peak[0],p.peak[1],zoneHash(p))}<table>`+
 tr('area',U.a(p.area_km2))+tr('flashes',p.flashes.toLocaleString(loc))+tr('peak','×'+nf(p.risk_max,1)+' '+T('avg').replace('× ',''))+
 tr('p_sleep',T('up_to')+' '+nf(p.sleep_p,2)+'%')+tr('p_fire',T('up_to')+' '+nf(p.fire_p,1)+'%')+
 tr('rain',T('mean')+' '+U.mm(p.rain_mm)+' · '+T('max')+' '+U.mm(p.rain_max))+tr('heat',U.t(p.tmax))+
 tr('elev',U.m(p.elev_min)+' – '+U.m(p.elev_max)+(p.elev_band!=null?' · '+T('eb'+p.elev_band):''))+tr('last',U.d(p.last)+agoTxt(p.last))+tr('watch',watchTxt(p.last));
 if(F.length)h+=tr('later',`<span style="color:#c92a2a">● ${cnt('sleeping')}</span> &nbsp;<span style="color:#777">● ${cnt('quick')}</span>`);
 h+='</table>';history.replaceState(null,'','#ds='+cur+'&'+zoneHash(p));const c=cellRows(ll.lat,ll.lng);if(c)h+=`<h4>${T('spot')}</h4><table>${c}</table>`;sheet(h)}
function fireCard(f){const e=T('e_'+f.kind).replace('{d}',f.delay_h==null?'':U.dur(f.delay_h));
 sheet(`<h3>🔥 ${f.name}</h3><div class="sub"><span class="pill" style="background:${FK[f.kind].c==='#fff'?'#888':FK[f.kind].c}">${T('k_'+f.kind)}</span> · ${f.state}</div>
 <p style="margin:6px 0">${e}</p><table>${tr('found',U.d(f.found))+tr('size',U.ac(f.acres))+
 tr('in_zone',f.zone?`<span class="pill" style="background:${COL[f.zone]}">${T('lv'+f.zone)}</span>`:T('outside'))}
 ${f.kind!=='no_strike'?`<tr><td colspan="2" style="text-align:left;font-weight:400;color:var(--mute)">${T(f.this_storm?'storm_yes':'storm_no')}</td></tr>`:''}</table>`)}
let FLT=[],TP=1440,TT=null,TMIN=0,ZF=[],UF=[],FIRES=[],ACARD=[],CCARD=[],CPLACE=[],ANIM=[],VIS={};
const GL={zones:['zones-f','zones-l'],flash:['flash'],quick:['quick'],no_strike:['no_strike'],sleeping:['sleeping'],active:['active'],caught:['caught'],untested:['unt-f','unt-l'],storm:[]},AK={animF:'f',animS:'s'};
const src=(id,d)=>map.getSource(id).setData(d);
function setVis(k,on){VIS[k]=on;(GL[k]||[]).forEach(l=>map.getLayer(l)&&map.setLayoutProperty(l,'visibility',on?'visible':'none'));
 const g=Object.keys(VIS).filter(x=>VIS[x]);Object.keys(AK).forEach(l=>map.getLayer(l)&&map.setFilter(l,['all',['==',['get','k'],AK[l]],['in',['get','g'],['literal',g]]]))}
// Значки вогню й блискавок — картинки на відеокарті (символьні шари): не налазять один на одного (як на сайтах погоди),
// найсильніші першими; при зумі з'являються й ховаються плавно.
function svgImg(svg,glow,id){return new Promise(ok=>{const im=new Image();im.onload=()=>{const c=document.createElement('canvas');c.width=c.height=64;
 const x=c.getContext('2d');x.shadowColor=glow;x.shadowBlur=id==='bolt'?10:5;x.drawImage(im,8,8,48,48);map.addImage(id,x.getImageData(0,0,64,64),{pixelRatio:2});ok()};
 im.onerror=ok;im.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg.replace('<svg ',`<svg xmlns='http://www.w3.org/2000/svg' width='48' height='48' `))})}
async function initLayers(){const S=(id,d)=>map.addSource(id,{type:'geojson',data:d||FC(),tolerance:.3}),A=o=>map.addLayer(o);
 S('land',{type:'Feature',properties:{},geometry:{type:'MultiPolygon',coordinates:BASE.land.map(p=>p.map(unpack))}});
 S('lines',{type:'Feature',properties:{},geometry:{type:'MultiLineString',coordinates:BASE.lines.map(unpack)}});
 S('trains',FC(TRAINS.map(b=>({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]],[b[0],b[1]]]}}))));
 ['zones','unt','flash','fires','active','caught','anim','pin'].forEach(k=>S(k));
 {const c=document.createElement('canvas');c.width=c.height=16;const x=c.getContext('2d');x.strokeStyle='rgba(112,72,232,.8)';x.lineWidth=2;
  [[-16,16,16,-16],[0,32,32,0],[-8,24,24,-8],[8,40,40,8]].forEach(q=>{x.beginPath();x.moveTo(q[0],q[1]);x.lineTo(q[2],q[3]);x.stroke()});map.addImage('hatch',x.getImageData(0,0,16,16),{pixelRatio:2})}
 A({id:'land',type:'fill',source:'land',paint:{'fill-color':css('--land')}});
 A({id:'land-l',type:'line',source:'land',paint:{'line-color':css('--border'),'line-width':R(1)}});
 A({id:'lines',type:'line',source:'lines',paint:{'line-color':css('--border'),'line-width':R(.6),'line-dasharray':[3,3]}});
 const lc=['match',['get','level'],1,COL[1],2,COL[2],4,COL[4],COL[8]];
 // SV1v: outside the trained regions - hatched, dashed purple frame, off by default; the card says the model was not checked here
 A({id:'unt-f',type:'fill',source:'unt',paint:{'fill-pattern':'hatch','fill-opacity':.85}});
 A({id:'unt-l',type:'line',source:'unt',paint:{'line-color':'#7048e8','line-width':R(1.5),'line-dasharray':[3,2]}});
 A({id:'zones-f',type:'fill',source:'zones',paint:{'fill-color':lc,'fill-opacity':['case',['==',['get','level'],1],.28,.42]}});
 A({id:'zones-l',type:'line',source:'zones',paint:{'line-color':lc,'line-width':R(1.5),'line-opacity':.95}});
 A({id:'trains',type:'line',source:'trains',paint:{'line-color':'#c2410c','line-width':R(1.5),'line-opacity':.7,'line-dasharray':[4,3.3]}});
 A({id:'flash',type:'circle',source:'flash',paint:{'circle-color':'#3b8fd9','circle-radius':R(1.2),'circle-opacity':.45}});
 ['quick','no_strike','sleeping'].forEach(k=>A({id:k,type:'circle',source:'fires',filter:['==',['get','kind'],k],
  paint:{'circle-color':FK[k].c,'circle-radius':R(FK[k].r),'circle-stroke-color':FK[k].ring,'circle-stroke-width':1.5}}));
 A({id:'active',type:'circle',source:'active',paint:{'circle-color':'#ff6b1a','circle-radius':R(1.8),'circle-opacity':.7}});
 A({id:'caught',type:'circle',source:'caught',paint:{'circle-color':['case',['get','burn'],'#c92a2a','#6d6458'],'circle-radius':R(9),
  'circle-stroke-color':['case',['get','burn'],'#ffd43b','#adb5bd'],'circle-stroke-width':3}});
 await Promise.all([svgImg(FIRE_SVG,'#ff6b1a','fire'),svgImg(BOLT_SVG,'#ffd43b','bolt')]);
 const sym=(id,img,off)=>A({id:id,type:'symbol',source:'anim',filter:['==',['get','k'],AK[id]],
  layout:{'icon-image':img,'icon-size':['interpolate',['linear'],['zoom'],1,['*',.8,['get','sz']],5,['get','sz'],11,['*',1.3,['get','sz']]],
   'icon-offset':off,'icon-padding':16,'symbol-sort-key':['get','o']},paint:{'icon-opacity':1,'icon-opacity-transition':{duration:0}}});
 sym('animS','bolt',[0,0]);sym('animF','fire',[0,-7]);
 A({id:'pin',type:'circle',source:'pin',paint:{'circle-color':'#1c7ed6','circle-radius':7,'circle-stroke-color':'#fff','circle-stroke-width':2}})}
// Мерехтіння вогню й спалахи блискавок — зміна прозорості на відеокарті (без елементів сторінки); фаза в кожного своя.
(function(){if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;let last=0;
 function tick(ts){requestAnimationFrame(tick);if(!ANIMON||ts-last<50)return;last=ts;
  if(VIS.active||VIS.caught){const f=['%',['+',ts/1100,['get','ph']],1];map.setPaintProperty('animF','icon-opacity',['+',.72,['*',.56,['abs',['-',f,.5]]]])}
  if(VIS.storm){const f=['%',['+',ts/3000,['get','ph']],1];map.setPaintProperty('animS','icon-opacity',['step',f,.6,.62,1,.66,.45,.69,1,.72,.6])}}
 requestAnimationFrame(tick)})();
function build(){if(!READY)return;TP=1440;if(TT){clearInterval(TT);TT=null}const D=DATA[cur],t0=D.t0||{};
 ZF=D.zones.features.filter(z=>z.properties.level>=ST.min).sort((a,b)=>a.properties.level-b.properties.level);
 src('zones',FC(ZF.map((z,i)=>({type:'Feature',geometry:z.geometry,properties:{level:z.properties.level,zi:i,t:t0[z.properties.id]||0}}))));
 UF=((D.untested||{}).features||[]).filter(z=>z.properties.level>=ST.min);src('unt',FC(UF.map((z,i)=>({type:'Feature',geometry:z.geometry,properties:{ui:i}}))));
 FLT=(D.flashes||[]).map(p=>p[2]||0);src('flash',FC((D.flashes||[]).map(p=>PT(p[0],p[1],{t:p[2]||0}))));
 ['flash','zones-f','zones-l'].forEach(l=>map.setFilter(l,null));
 map.setPaintProperty('flash','circle-color','#3b8fd9');map.setPaintProperty('flash','circle-radius',R(1.2));map.setPaintProperty('flash','circle-opacity',.45);
 // 08.11 (Олекса: «ніби пекло»): усі пожежі — дрібні точки; анімовані значки — лише ті, що не налазять один на одного.
 ANIM=[];CCARD=[];ACARD=[];CPLACE=[];
 // Олекса 11.11: «не вірю, що ту сплячу пожежу досі ніхто не погасив». Журнал — це історія: одна пожежа,
 // бачена кілька разів, — одна позначка; а «Зараз» звіряє з вогнем NASA за останні 24 год.
 // A place = the same or touching 0.1 degree cells, on any day: the rule of caught_chance.caught_places,
 // so the map has as many markers as the counter on the home page.
 const places=log=>{const cells=new Map(),out=[];
  log.forEach(c=>{const x=Math.floor(c[1]*10),y=Math.floor(c[0]*10),k=x+','+y;if(!cells.has(k))cells.set(k,{x:x,y:y,g:[]});cells.get(k).g.push(c)});
  for(const [k,first] of cells){cells.delete(k);const group=[first];
   for(const f of group)for(let a=f.x-1;a<=f.x+1;a++)for(let b=f.y-1;b<=f.y+1;b++){const n=a+','+b;if(cells.has(n)){group.push(cells.get(n));cells.delete(n)}}
   out.push(group.flatMap(f=>f.g).sort((p,q)=>p[3]<q[3]?-1:p[3]>q[3]?1:0))}
  return out};
 const near=(a,b)=>Math.abs(a[0]-b[0])<.03&&Math.abs(a[1]-b[1])<.035,cf=[],af=[];
 places(D.caught||[]).forEach((g,i)=>{const c=g[0],l=g[g.length-1],burn=(DATA.live.active||[]).some(a=>g.some(s=>near(a,s)));
  const card=()=>sheet(`<h3>🔥 ${T('c_t')}</h3><div class="sub">${ll2(c[0],c[1])}</div><p style="margin:6px 0">${T('c_s').replace('{h}',U.dur(c[7]))}</p><p style="margin:6px 0;font-weight:700;color:${burn?'#c92a2a':'var(--mute)'}">${T('c_now')}: ${T(burn?'c_burn':'c_out')}</p><table>${tr('c_zone','#'+c[4]+' · '+T('lv'+c[5]))}${tr('c_strike',U.d(c[6]))}${tr('c_first',U.d(c[3]))}${g.length>1?tr('c_last',U.d(l[3]))+tr('c_times',g.length+' '+T('c_x')):''}${tr('c_after',U.dur(c[7]))}</table>`+acts(c[0],c[1],markHash('c',c)));
  CCARD.push(card);CPLACE.push(g);cf.push(PT(c[0],c[1],{i:i,burn:burn}));
  if(burn)ANIM.push({ll:[c[0],c[1]],w:1e9,g:'caught',k:'f',i:i,card:card})});
 src('caught',FC(cf));
 (D.active||[]).forEach((a,i)=>{const card=()=>sheet(`<h3>🔥 ${T('a_t')}</h3><div class="sub">${ll2(a[0],a[1])}</div><p style="margin:6px 0">${T('a_s')}</p><table>${tr('a_n',a[2])}${tr('a_frp',nf(a[3],0)+' MW')}${tr('a_time',U.d(a[4]))}</table>`+acts(a[0],a[1],markHash('f',a)));
  ACARD.push(card);af.push(PT(a[0],a[1],{i:i}));
  if(i<600)ANIM.push({ll:[a[0],a[1]],w:a[3],g:'active',k:'f',i:i,card:card})});
 src('active',FC(af));
 {const g={};(D.flashes||[]).forEach(p=>{const k=Math.floor(p[0]*2)+','+Math.floor(p[1]*2);const c=g[k]||(g[k]=[0,0,0]);c[0]++;c[1]+=p[0];c[2]+=p[1]});
  Object.values(g).filter(c=>c[0]>=8).forEach((c,i)=>{const ll=[c[1]/c[0],c[2]/c[0]];
   ANIM.push({ll:ll,w:c[0]*3,g:'storm',k:'s',i:i,card:()=>sheet(`<h3>⚡ ${T('st_t2')}</h3><div class="sub">${ll2(ll[0],ll[1])}</div><p>${T('st_s')}</p>`)})})}
 ANIM.sort((a,b)=>b.w-a.w);
 src('anim',FC(ANIM.map((a,j)=>PT(a.ll[0],a.ll[1],{ai:j,g:a.g,k:a.k,o:-a.w,
  ph:a.k==='f'?((a.i%7)*.37/1.1)%1:((a.i*.53)%3)/3,sz:(a.k==='f'?Math.round(18+Math.min(10,Math.sqrt(a.w)*.35)):22)/24}))));
 FIRES=D.fires||[];src('fires',FC(FIRES.map((f,i)=>PT(f.lat,f.lon,{kind:f.kind,fi:i}))));
 ['zones','untested','flash','quick','no_strike','sleeping','active','storm','caught'].forEach(k=>setVis(k,!!ST[k]||(k==='flash'&&cur==='live')));
 document.querySelectorAll('#lyp input').forEach(i=>{i.checked=!!ST[i.name]||(i.name==='flash'&&cur==='live');i.parentNode.style.display=(['quick','sleeping','no_strike'].includes(i.name)&&!(D.fires||[]).length)||(i.name==='active'&&!(D.active||[]).length)||(i.name==='caught'&&!(D.caught||[]).length)||(i.name==='untested'&&!UF.length)?'none':''});
 {const R=(D.fires||[]).filter(f=>f.kind!=='no_strike'),a=R.filter(f=>f.zone>=2).length,c=document.getElementById('fcap');c.textContent=R.length?T('fcap').replace('{a}',a).replace('{n}',R.length).replace('{v}',plural(a,T('fcap_v'))):''}
 const p=D.stats,nz=cur==='live'&&!D.zones.features.length;document.querySelector('#leg .bar').style.display=nz?'none':'';document.getElementById('legs').style.display=nz?'none':'';
 document.getElementById('note').innerHTML=(nz?`<b>${T('no_z')}</b><br>`:'')+(cur==='demo'?T('demo_note'):T('live_note')).replace('{n}',(p.flashes||0).toLocaleString(loc)).replace('{f}',plural(p.flashes||0,T('flash_f'))).replace('{t}',U.d(p.generated.slice(0,16)));
 {const m=document.getElementById('notem'),n=document.getElementById('note');m.innerHTML=nz?T('no_z'):`⚡ ${(p.flashes||0).toLocaleString(loc)} ${plural(p.flashes||0,T('flash_f'))} · ${U.d(p.generated.slice(0,16))}`;m.title=n.textContent}
 document.querySelectorAll('#ds button').forEach(b=>b.classList.toggle('on',b.dataset.k===cur));
 tpInit()}
function tpShow(m){TP=m;const rec=['>',['get','t'],m-60],on=m<1440,zf=['<=',['get','t'],m];
 map.setFilter('flash',zf);map.setFilter('zones-f',zf);map.setFilter('zones-l',zf);
 map.setPaintProperty('flash','circle-color',on?['case',rec,'#ffd400','#3b8fd9']:'#3b8fd9');
 map.setPaintProperty('flash','circle-radius',R(on?['case',rec,3,1.6]:1.6));
 map.setPaintProperty('flash','circle-opacity',on?['case',rec,1,.7]:.7);
 const t0=new Date(DATA.demo.t_start+':00:00Z').getTime()+m*6e4,d=new Date(t0);
 document.getElementById('tpl').textContent=d.toISOString().slice(5,10).replace('-','.')+' '+d.toISOString().slice(11,16)+' '+T('tp_utc');
 document.getElementById('tps').value=m}
function tpInit(){TMIN=FLT.length?Math.floor(FLT.reduce((a,b)=>a<b?a:b,1e9)/60)*60:0;TMIN=Math.max(0,Math.min(TMIN,1380));document.getElementById('tps').min=TMIN;const e=document.getElementById('tp');e.classList.toggle('on',cur==='demo'&&FLT.length>0);if(cur==='demo')tpShow(1440);document.getElementById('tpp').textContent='▶︎'}
(function(){const b=document.getElementById('tpp'),r=document.getElementById('tps');
 const stop=()=>{if(TT){clearInterval(TT);TT=null}b.textContent='▶︎'};
 r.oninput=()=>{stop();tpShow(+r.value)};
 b.onclick=()=>{if(TT){stop();return}if(TP>=1440)tpShow(TMIN);b.textContent='⏸︎';TT=setInterval(()=>{if(TP>=1440){stop();return}tpShow(Math.min(1440,TP+15))},120)}})();
const CL=['animF','animS','caught','sleeping','no_strike','quick','active'];
map.on('click',e=>{document.getElementById('lyp').style.display='none';if(!READY)return;WAITF=null;const p=e.point,ll={lat:e.lngLat.lat,lng:e.lngLat.lng};
 const f=map.queryRenderedFeatures([[p.x-7,p.y-7],[p.x+7,p.y+7]],{layers:CL}).sort((a,b)=>CL.indexOf(a.layer.id)-CL.indexOf(b.layer.id))[0];
 if(f){const q=f.properties,id=f.layer.id;if(id==='animF'||id==='animS')ANIM[q.ai].card();else if(id==='caught')CCARD[q.i]();else if(id==='active')ACARD[q.i]();else fireCard(FIRES[q.fi]);return}
 const z=map.queryRenderedFeatures(p,{layers:['zones-f']})[0];if(z){zoneCard(ZF[z.properties.zi],ll);return}
 const u=map.queryRenderedFeatures(p,{layers:['unt-f']})[0];if(u){const q=UF[u.properties.ui].properties;sheet(`<h3>${T('unt_t')} <span class="pill" style="background:#7048e8">${T('lv'+q.level)}</span></h3><div class="sub">${ll2(ll.lat,ll.lng)}</div><p style="margin:6px 0">${T('unt_s')}</p>${REV.some(b=>ll.lng>=b[0]&&ll.lng<=b[2]&&ll.lat>=b[1]&&ll.lat<=b[3])?`<p style="margin:6px 0;color:#b91c1c"><b>⚠ ${T('unt_rev')}</b></p>`:''}`);return}
 spotCard(ll)});
CL.concat(['zones-f','unt-f']).forEach(l=>{map.on('mouseenter',l,()=>map.getCanvas().style.cursor='pointer');map.on('mouseleave',l,()=>map.getCanvas().style.cursor='')});
document.querySelectorAll('#ds button').forEach(b=>b.onclick=()=>{WAITF=null;cur=b.dataset.k;document.getElementById('sheet').style.display='none';build();
 if(cur==='live')map.flyTo({center:[-85,15],zoom:2});
 if(cur==='demo')map.flyTo({center:[-121.5,41.6],zoom:5});
 history.replaceState(null,'','#ds='+cur)});
document.getElementById('tpb').onclick=topCard;
document.getElementById('lyb').onclick=()=>{const p=document.getElementById('lyp');p.style.display=p.style.display==='block'?'none':'block'};
{const lp=document.getElementById('lyp');document.getElementById('lypx').onclick=()=>lp.style.display='none';map.on('movestart',()=>lp.style.display='none')}
document.querySelectorAll('#lyp input').forEach(i=>i.onchange=()=>{ST[i.name]=i.checked;save(ST);if(READY)setVis(i.name,i.checked)});
(function(){const q=document.getElementById('sq'),mk=[];q.placeholder=T('s_ph');document.getElementById('me').title=T('s_me');document.getElementById('sg').title=T('s_go');
// zoom 6: close enough to see the place, far enough to still see borders, zones and flashes around it
function fly(lat,lon,z){if(READY)src('pin',FC([PT(lat,lon)]));map.flyTo({center:[lon,lat],zoom:(z||7)-1,speed:1.4})}
function coords(t){const m=t.trim().match(/^(-?\d+(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d+(?:[.,]\d+)?)$/);if(!m)return null;const a=+m[1].replace(',','.'),b=+m[2].replace(',','.');return Math.abs(a)<=90&&Math.abs(b)<=180?[a,b]:null}
const nm=x=>x.toLowerCase().replace(/[\s\-'’`.()]/g,'').replace(/ё/g,'е');function local(t){const k=nm(t);if(!k)return null;let best=null;for(const c of CITIES)for(const n of [c[0],c[1]]){const v=nm(n);const sc=v===k?3:v.startsWith(k)?2:v.includes(k)?1:0;if(sc&&(!best||sc>best[0]))best=[sc,c]}return best&&best[1]}
async function go(){const t=q.value.trim();if(!t)return;const c=coords(t);if(c){fly(c[0],c[1]);return}const lc=local(t);if(lc){fly(lc[2],lc[3]);return}
try{const r=await fetch('https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&accept-language='+ST.lang+'&q='+encodeURIComponent(t));const j=await r.json();
if(j&&j[0])fly(+j[0].lat,+j[0].lon);else toast(T('s_nf'))}catch(e){toast(T('s_nf'))}}
q.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();go()}});document.getElementById('sg').onclick=go;
document.getElementById('me').onclick=()=>{if(!navigator.geolocation){toast(T('s_err'));return}
navigator.geolocation.getCurrentPosition(p=>fly(p.coords.latitude,p.coords.longitude,8),e=>toast(T(e&&e.code===1?'s_den':'s_err')),{timeout:10000,maximumAge:60000})};
['mousedown','dblclick','wheel','touchstart'].forEach(n=>document.getElementById('srch').addEventListener(n,e=>e.stopPropagation()))})();
(function(){const g=document.getElementById('leg'),b=document.getElementById('legx');let m=innerWidth<=640;try{const v=localStorage.getItem('sf_leg_min');if(v!==null)m=v==='1'}catch(e){}
 const set=v=>{m=v;g.classList.toggle('min',m);b.textContent=m?'▴':'▾';try{localStorage.setItem('sf_leg_min',m?'1':'0')}catch(e){}};
 set(m);g.querySelector('.lh').onclick=()=>set(!m)})();
// Phone: the storm player sits just above the legend, whatever the legend's height (SVIT-36).
(function(){const g=document.getElementById('leg'),p=document.getElementById('tp');
 const place=()=>{p.style.bottom=innerWidth<=640?Math.round(innerHeight-g.getBoundingClientRect().top+8)+'px':''};
 if(window.ResizeObserver)new ResizeObserver(place).observe(g);addEventListener('resize',place);place()})();
document.getElementById('leg').querySelector('.bar').innerHTML=LV.map(l=>`<span style="--c:${COL[l]}" data-t="lv${l}"></span>`).join('');
const HS=new URLSearchParams(location.hash.slice(1));if(HS.get('ds')in DATA)cur=HS.get('ds');
applyT();
// Олекса 11.11: «щоб чорний колір переливався у карту і нічого не лагало». Завіса кольору теми тримає екран,
// поки мапа вантажиться; знімаємо, коли MapLibre домалював усе (подія idle), і повільно.
const VEIL=(function(){const v=document.getElementById('veil'),t0=performance.now();let done=false;
 const off=()=>{if(done)return;done=true;ANIMON=true;if(v){v.classList.add('off');setTimeout(()=>v.remove(),1800)}};
 setTimeout(off,9000);return()=>setTimeout(()=>requestAnimationFrame(off),Math.max(0,700-(performance.now()-t0)))})();
map.on('load',()=>initLayers().then(()=>{READY=true;build();if(cur==='live')map.jumpTo({center:[-85,15],zoom:2});
 if(HS.get('z'))openZoneLink(HS.get('z'));else for(const k of ['c','f'])if(HS.get(k)){goMark(k,HS.get(k));break}
 map.once('idle',VEIL)}));
// Пожежі NASA наживо з сервера Picardo (оновлює щогодини; Олекса 09.11: «у прямому часі»). На claude.ai запит заблоковано — лишаються вбудовані.
fetch('https://mellow-vibrancy-production-991c.up.railway.app/sf/fires').then(r=>r.ok?r.json():null).then(j=>{if(!j||!j.cells||!j.cells.length)return;
 DATA.live.active=j.cells;if(cur==='live'&&READY){build();if(WAITF)goMark('f',WAITF)}}).catch(()=>{});
(function(){const o=document.getElementById('intro'),b=o.querySelector('.ib'),d=o.querySelector('.idots'),nx=document.getElementById('inx');let i=0;
 const ic=[`🌩️`,`🎨`,`👆`],bar='<div class="bar">'+LV.map(l=>`<span style="--c:${COL[l]}">${T('lv'+l)}</span>`).join('')+'</div>';
 const draw=()=>{b.innerHTML=`<div class="ie">${ic[i]}</div><h3>${T('in'+(i+1)+'t')}</h3><p>${T('in'+(i+1))}</p>`+(i===1?bar:'');
  d.innerHTML=ic.map((_,k)=>`<span class="${k===i?'on':''}"></span>`).join('');nx.textContent=T(i<2?'in_next':'in_go')};
 const close=()=>{o.classList.remove('on');try{localStorage.setItem('sf_intro','1')}catch(e){}};
 const show=()=>{i=0;draw();o.classList.add('on');nx.focus()};
 nx.onclick=()=>{if(i<2){i++;draw()}else close()};document.getElementById('isk').onclick=close;
 o.onclick=e=>{if(e.target===o)close()};document.addEventListener('keydown',e=>{if(e.key==='Escape'&&o.classList.contains('on'))close()});
 document.getElementById('legq').onclick=e=>{e.stopPropagation();show()};
 let seen=false;try{seen=localStorage.getItem('sf_intro')==='1'}catch(e){}
 if(!seen&&!['z','c','f'].some(k=>HS.get(k)))show()})();
