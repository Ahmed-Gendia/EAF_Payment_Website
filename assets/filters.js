for(const select of document.querySelectorAll('select.searchable')){
 const search=document.createElement('input');
 search.type='search';search.placeholder=document.documentElement.lang==='ar'?'ابحث ثم اختر':'Search then select';
 search.setAttribute('aria-label',search.placeholder+' '+select.labels[0].textContent);
 select.before(search);
 search.oninput=()=>{for(const option of select.options)option.hidden=!!option.value&&!option.text.toLowerCase().includes(search.value.toLowerCase())};
}
