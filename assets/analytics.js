const specs=JSON.parse(document.getElementById('graph-data').textContent);
const rtl=document.documentElement.dir==='rtl';
const colors=['#155477','#13a382','#d99b25','#ba3550','#6860b3','#24829c'];
for(const canvas of document.querySelectorAll('[data-graph]')){
 const c=specs[canvas.dataset.graph],ring=c.kind==='doughnut',horizontal=c.kind==='bar'&&c.labels.length>4;
 if(horizontal)canvas.parentElement.style.height=Math.max(280,c.labels.length*32)+'px';
 const fmt=n=>Number(n).toLocaleString(rtl?'ar-EG':'en',{minimumFractionDigits:c.unit?2:0})+' '+c.unit;
 canvas.setAttribute('aria-label',c.title+' '+c.labels.map((k,i)=>k+' '+fmt(c.values[i])).join(', '));
 new Chart(canvas,{type:c.kind,data:{labels:c.labels,datasets:[{label:c.unit||c.title,data:c.values.map(Number),borderColor:c.kind==='line'?colors[0]:'#fff',borderWidth:2,backgroundColor:colors,pointRadius:5,borderRadius:5}]},options:{responsive:true,maintainAspectRatio:false,indexAxis:horizontal?'y':'x',plugins:{legend:{position:'bottom',rtl},tooltip:{rtl,textDirection:rtl?'rtl':'ltr',callbacks:{label:ctx=>fmt(ctx.raw)}}},scales:ring?{}:{[horizontal?'x':'y']:{beginAtZero:true,ticks:{precision:c.unit?2:0}}}}});
}
