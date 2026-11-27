
const DEF={lang:(navigator.language||'en').startsWith('uk')?'uk':'en',units:'metric',theme:'dark',start:'live',v16:2,
  zones:true,sleeping:true,quick:true,no_strike:false,flash:false,active:false,storm:true,caught:true,untested:true,min:2};
function S(){let s={};try{s=JSON.parse(localStorage.getItem('sf_settings')||'{}')}catch(e){}if(!s.v16)delete s.start;if((s.v16||0)<2)delete s.untested;return Object.assign({},DEF,s)}
function save(s){try{localStorage.setItem('sf_settings',JSON.stringify(s))}catch(e){}}
const ST=S();
if(ST.theme!=='auto')document.documentElement.setAttribute('data-theme',ST.theme);
const T=k=>(I[ST.lang]&&I[ST.lang][k])||I.en[k]||k;
function applyT(){document.documentElement.lang=ST.lang;document.querySelectorAll('[data-t]').forEach(e=>e.innerHTML=T(e.dataset.t))}
document.addEventListener('DOMContentLoaded',applyT);
