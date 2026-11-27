(function(){const b=document.getElementById('figbox'),im=b.querySelector('img'),x=b.querySelector('button');
let last=null;function close(){b.classList.remove('on','z');document.body.style.overflow='';im.removeAttribute('src');if(last)last.focus();}
document.querySelectorAll('img.fig').forEach(f=>{f.tabIndex=0;f.setAttribute('role','button');
const open=()=>{last=f;im.src=f.src;im.alt=f.alt;b.classList.add('on');b.scrollTo(0,0);document.body.style.overflow='hidden';x.focus();};
f.addEventListener('click',open);f.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}});});
im.addEventListener('click',e=>{e.stopPropagation();b.classList.toggle('z');});
x.addEventListener('click',e=>{e.stopPropagation();close();});b.addEventListener('click',close);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&b.classList.contains('on'))close();});})();