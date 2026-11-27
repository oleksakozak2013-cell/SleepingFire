
const f=document.getElementById('f');
f.querySelectorAll('select,input').forEach(e=>{const v=ST[e.name];if(e.type==='checkbox')e.checked=!!v;else e.value=String(v);
 e.addEventListener('change',()=>{ST[e.name]=e.type==='checkbox'?e.checked:(e.name==='min'?+e.value:e.value);save(ST);
  if(e.name==='theme'){if(ST.theme==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',ST.theme)}
  applyT();const t=document.getElementById('toast');t.classList.add('show');setTimeout(()=>t.classList.remove('show'),1200)})});
document.getElementById('reset').onclick=e=>{e.preventDefault();try{localStorage.removeItem('sf_settings')}catch(_){}location.reload()};
