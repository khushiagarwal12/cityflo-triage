// Optional page check (needs: npm i jsdom). Usage: node check_page.js index.html [ids-to-untick...]
const {JSDOM,VirtualConsole}=require("jsdom");const fs=require("fs");
const errs=[];const vc=new VirtualConsole();vc.on("jsdomError",e=>errs.push(e.message));
const d=new JSDOM(fs.readFileSync(process.argv[2],"utf8"),{runScripts:"dangerously",virtualConsole:vc});
const w=d.window,q=i=>w.document.getElementById(i);
process.argv.slice(3).forEach(id=>{const c=q("c-"+id);c.checked=false;c.dispatchEvent(new w.Event("change"))});
const ids=s=>[...q(s).querySelectorAll(".meta b")].map(e=>e.textContent);
console.log(JSON.stringify({errors:errs,pwned:!!w.PWNED,stats:[...q("stats").children].map(e=>e.textContent),subs:[...q("subs").children].map(e=>e.textContent),
 ev:q("ev").textContent,verdict:[q("verdict").className,q("verdict").textContent],eyebrow:q("eyebrow").textContent,title:q("h1").textContent,
 evidence:ids("cluster"),safety:ids("held"),followup:ids("fu"),why:q("why").textContent,tabs:[...q("tabs").children].map(e=>e.textContent),
 notes:[...w.document.querySelectorAll(".note")].map(e=>e.textContent),text:w.document.body.textContent}));
