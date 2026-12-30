for(const button of document.querySelectorAll('[data-copy]')){
 button.addEventListener('click',async()=>{
 const account=document.getElementById(button.dataset.copy);
 try {await navigator.clipboard.writeText(account.textContent);button.textContent=document.documentElement.lang==='ar'?'تم النسخ':'Copied'}
 catch {const range=document.createRange();range.selectNodeContents(account);getSelection().removeAllRanges();getSelection().addRange(range)}
 });
}