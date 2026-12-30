const {chromium}=require('playwright');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 const page=await browser.newPage({javaScriptEnabled:false,offline:true});
 await page.route('**/*',route=>route.abort());
 await page.setContent(require('fs').readFileSync(0,'utf8'));
 process.stdout.write(await page.pdf({format:'A4',printBackground:true}));
 }finally{await browser.close()}
})().catch(()=>process.exitCode=1);

