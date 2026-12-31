const club=document.getElementById("id_code");
const region=document.getElementById("club-region");
function setRegion(){
 const entry=Array.from(club.list.options).find(o=>o.value===club.value || o.value.split(" · ")[0]===club.value);
 region.value=entry?.dataset.region || "";
}
club.addEventListener("input",setRegion);
setRegion();
