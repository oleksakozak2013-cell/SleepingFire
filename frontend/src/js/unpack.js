function unpack(a){const k=a[0]/1000,o=[];let x=0,y=0;for(let i=1;i<a.length;i+=2){x+=a[i];y+=a[i+1];o.push([x*k,y*k])}return o}
// SVIT-113: zone properties come as a table {k,p,g} (pack.columns); turn back into GeoJSON features
function unCols(fc){const c=fc&&fc.features;if(!c||Array.isArray(c))return;const V=c.v.map(unCol);fc.features=c.g.map((g,i)=>{const p={};c.k.forEach((k,j)=>p[k]=Array.isArray(V[j])?V[j][i]:V[j].c);return {type:'Feature',geometry:g,properties:p}})}
// SVIT-113: cells come as sorted key steps + value columns (pack.pack_cells); {c:v} = same v in every cell
// a column: plain list, {s,i} = integers/s, {s,d} = steps from the previous cell, /s (pack.shortest)
function unCol(c){if(Array.isArray(c)||'c' in c)return c;let v=0;return c.i?c.i.map(a=>a/c.s):c.d.map(a=>(v+=a)/c.s)}
function unCells(C){const q=C.packed,o={},V=q.v.map(unCol);let x=0,y=0;for(let i=0;i<q.k.length;i+=2){x+=q.k[i];y+=q.k[i+1];const n=i/2;o[x+','+y]=V.map(c=>Array.isArray(c)?c[n]:c.c)}return o}
// SVIT-110: zone outlines and flashes come packed (map_data.slim); turn them back into plain GeoJSON / [lat,lng]
function unpackData(D){for(const k in D){const p=D[k];['zones','untested'].forEach(z=>{unCols(p[z]);((p[z]||{}).features||[]).forEach(f=>{const g=f.geometry;if(!g.packed)return;g.coordinates=g.type==='Polygon'?g.coordinates.map(unpack):g.coordinates.map(q=>q.map(unpack));delete g.packed})});if(p.flashes&&p.flashes.packed)p.flashes=unpack(p.flashes.packed);if(p.cells&&p.cells.packed)p.cells=unCells(p.cells);if(p.cells_t0){const b=Date.parse(p.cells_t0+'Z');for(const c of Object.values(p.cells))c[6]=new Date(b+c[6]*6e4).toISOString().slice(0,16);delete p.cells_t0}}return D}
