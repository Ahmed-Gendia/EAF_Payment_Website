const selection=document.querySelector('#selection');
const count=document.querySelector('#count');
const amount=document.querySelector('#amount');
const unit=Math.round(Number(selection.dataset.price)*100);
let queue=Promise.resolve(), failed=false;
selection.addEventListener('change',event=>{
 if(event.target.name!=='athletes')return;
 count.textContent=Number(count.textContent)+(event.target.checked?1:-1);
 amount.textContent=(unit*Number(count.textContent)/100).toFixed(2);
 const data=new FormData(selection);
 data.set('pick','save');
 queue=queue.then(async()=>{
   const res=await fetch(location.href,{method:'POST',body:data});
   if(!res.ok||res.redirected)throw Error();
 }).catch(()=>{failed=true;});
});
async function afterSave(e,next){
 e.preventDefault();await queue;
 if(failed){alert(document.documentElement.lang==='ar'?'تعذر حفظ الاختيارات. أعد تحميل الصفحة.':'Selection failed. Reload the page.');return;}
 next();
}
document.querySelectorAll('.pages a').forEach(a=>a.onclick=e=>afterSave(e,()=>location.assign(a.href)));
for(const form of [selection,document.querySelector('#filters')]){
 form.onsubmit=e=>afterSave(e,()=>{
  if(e.submitter?.name){const input=document.createElement('input');input.type='hidden';input.name='pick';input.value=e.submitter.value;form.append(input);}
  form.submit();
 });
}

