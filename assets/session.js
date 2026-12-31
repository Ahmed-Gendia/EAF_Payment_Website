// Keep unfinished work only in this document. No storage, polling or automatic submission.
(()=>{
 const dialog=document.querySelector('#session-dialog'),form=document.querySelector('#resume-session');
 const extend=document.querySelector('#extend-session'),warning=document.querySelector('#idle-message');
 const sensitive=/^\/(control|settings|cases|identity|delegations|review|do)\//.test(location.pathname)&&!!form.elements.otp;
 let state,deadline,absolute,fresh,last,timer,locked=false,busy=false;
 function show(lock){
   locked=lock;
   form.hidden=!lock;
   extend.hidden=warning.hidden=lock;
   if(!dialog.open)dialog.showModal();
 }
 function check(){
   clearTimeout(timer);
   const left=deadline-Date.now();
   if(left<=0){show(true);return}
   if(left<=120000)show(absolute===deadline);
   timer=setTimeout(check,left>120000?left-120000:left);
 }
 function update(data){
   state=data;
   last=Date.now();
   absolute=last+1000*data.absolute;
   deadline=Math.min(absolute,last+1000*data.idle);
   fresh=last+1000*data.fresh;
   locked=false;
   dialog.close();
   check();
 }
 async function send(resume){
   if(busy)return;
   busy=true;
   const body=resume?new FormData(form):new FormData();
   body.set('binding',state.binding);
   body.set('csrfmiddlewaretoken',form.elements.csrfmiddlewaretoken.value);
   try{
     const res=await fetch(resume?form.action:'/session/extend/',{method:'POST',body,mode:'same-origin'});
     if(!res.ok)throw Error();
     const data=await res.json();
     if(data.csrf)document.querySelectorAll('input[name=csrfmiddlewaretoken]').forEach(el=>{el.defaultValue=el.value=data.csrf});
     form.querySelector('[role=alert]').hidden=true;
     if(resume&&document.querySelector("[data-step-up]")){location.replace(location.href);return}
     update(data);
   }catch{
     show(true);
     form.querySelector('[role=alert]').hidden=!resume;
   }finally{
     if(resume)form.reset();
     busy=false;
   }
 }
 dialog.addEventListener('cancel',e=>e.preventDefault());
 extend.onclick=()=>send(false);
 form.onsubmit=e=>{e.preventDefault();send(true)};
 document.addEventListener('submit',e=>{
   if(e.target===form || e.target.action.endsWith('/exit/'))return;
   if(locked||Date.now()>=deadline||(sensitive&&Date.now()>=fresh&&e.target.method==='post')){
      e.preventDefault();e.stopImmediatePropagation();show(true);
   }
 },true);
 function activity(e){
   if(!e.isTrusted||dialog.open||document.hidden)return;
   if(Date.now()>=deadline)show(true);
   else if(Date.now()-last>=30000)send(false);
 }
 for(const event of ['input','keydown','pointerdown','wheel'])document.addEventListener(event,activity,{passive:true});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!locked)check()});
 update(JSON.parse(document.querySelector('#session-clock').textContent));
 if(document.querySelector('[data-step-up]'))show(true);
})();
