const calc=require('./Calculo_PMC.js'); const fs=require('fs');
const t=Date.now(); const r=calc(JSON.parse(fs.readFileSync('input.json','utf8')));
fs.writeFileSync('output.json',JSON.stringify(r));
console.log('ms',Date.now()-t, Object.fromEntries(Object.entries(r).filter(([k,v])=>Array.isArray(v)).map(([k,v])=>[k,v.length])));
