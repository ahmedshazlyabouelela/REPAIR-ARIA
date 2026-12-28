'use strict';
(()=>{
 const $=s=>document.getElementById('ai-'+s);
 const el=(p,tag,txt='',cls='')=>{let e=document.createElement(tag);e.textContent=txt;if(cls)e.className=cls;p.append(e);return e};
 const button=(p,t,f)=>{const b=el(p,'button',t);b.type='button';b.onclick=f;return b};
 const models={
 vcg:[{bids:[8,5,3],slots:2},'One slot per team. Enter up to four bids.'],
 game:[{A:[[3,0],[5,1]],B:[[3,5],[0,1]]},'A and B are the row and column player payoffs.'],
 transport:[{supply:[20,30,25],demand:[25,20,30],cost:[[2,5,4],[3,2,5],[4,3,2]]},'Optional cap matrix: zero blocks a lane. Balance totals first.'],
 binary:[{sense:'max',c:[8,5,6,4],A:[[4,3,3,2],[1,1,1,1]],b:[7,2]},'Binary choices. A·x ≤ b.'],
 lp:[{sense:'max',c:[3,5],A:[[1,0],[0,2],[3,2]],b:[4,12,18]},'Continuous x ≥ 0, A·x ≤ b. SciPy for general models.'],
 integer:[{sense:'max',c:[3,2],A:[[2,3]],b:[7]},'Integer x ≥ 0, A·x ≤ b. SciPy for general models.']};
 let entries=[],base=null,busy=false,info={},rec=null;
 try{entries=JSON.parse(localStorage.getItem('aria-r1')||'[]');base=JSON.parse(localStorage.getItem('aria-base')||'null')}catch{}
 const api=async body=>{const res=await fetch('api/aria',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await res.json();if(!res.ok)throw Error(data.error||'Request failed.');return data};
 function refresh(){
   $('float').hidden=location.hash==='#aria';
   let s=window.AriaSim?.snapshot().frame?.summary;
   const b=base??window.RepairArena.read();
   $('context').textContent=(s?s.scenario+' · step '+s.ticks+'  |  ':'')+(base?'Chat':'Arena')+' · '+(b.budget??280)+' credits · '+(b.deadline??165)+' min · '+(b.reserve??15)+'% reserve · '+(b.count??3)+' robots';
   $('status').textContent=({offline:'On-device search and calculations. No language model is called.',local:'Ollama on this laptop · '+(info.local||'qwen2.5:3b')+' · falls back to local search.',cloud:'Course questions, recent prompts and excerpts go to OpenAI when a key is configured.',hybrid:'OpenAI first for course answers, then Ollama and local search. Course excerpts and recent questions may leave this device.'})[$('mode').value]+'   •   '+(info.scipy?'SciPy ready':'SciPy optional')+(['hybrid','cloud'].includes($('mode').value)?(info.cloud?' · key configured':' · no API key'):'');
 }
 window.AriaUI={refresh};
 function plot(root,g){
   let canvas=el(root,'canvas');canvas.width=840;canvas.height=430;canvas.style.width='500px';canvas.setAttribute('aria-label','Feasible region and optimal solution');
   const ctx=canvas.getContext('2d'), bound=k=>Math.min(...g.A.map((row,i)=>row[k]?g.b[i]/row[k]:Infinity))*1.1;
   const w=bound(0),h=bound(1),X=x=>60+x/w*740,Y=y=>370-y/h*330;
   ctx.fillStyle='#244c40';
   for(let i=0;i<740;i++){
     const x=w*i/740;let y=h;
     g.A.forEach(([a,b],j)=>{if(b)y=Math.min(y,(g.b[j]-a*x)/b);else if(a*x>g.b[j])y=0});
     if(y>0)ctx.fillRect(60+i,Y(y),1,370-Y(y));
   }
   ctx.strokeStyle='#c5cabe';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(60,30);ctx.lineTo(60,370);ctx.lineTo(810,370);ctx.stroke();
   ctx.fillStyle='#ddd';ctx.font='21px Arial';ctx.fillText('0',35,395);ctx.fillText('x2',15,29);ctx.fillText('x1',790,403);
   ctx.fillStyle='#ffcb78';ctx.beginPath();ctx.arc(X(g.x[0]),Y(g.x[1]),9,0,7);ctx.fill();ctx.fillText('Optimal ('+g.x.map(x=>+x.toFixed(3)).join(', ')+')',Math.min(555,X(g.x[0])+13),Math.max(28,Y(g.x[1])-14));ctx.fillText('Shaded: LP feasible region',65,412)
 }
 function render(){
   $('output').replaceChildren();$('history').replaceChildren();$('intro').hidden=!!entries.length;
   for(const [i,{q,a}] of entries.entries()){
     button($('history'),q,()=>{if(i){entries.unshift(...entries.splice(i,1));render()}$('output').scrollIntoView({behavior:'smooth'})});
     const card=el($('output'),'article','','ai-answer');
     const head=el(card,'div','','ai-result-head');el(head,'span',a.tool,'ai-tag');
     if(window.speechSynthesis)button(head,'Read / stop',()=>{if(speechSynthesis.speaking){speechSynthesis.cancel();return}const u=new SpeechSynthesisUtterance(a.answer);u.lang='en-US';speechSynthesis.speak(u)});
     el(card,'h2',q);
     if(a.notice)el(card,'p',a.notice,'ai-notice');
     if(a.facts){let f=el(card,'div','','ai-facts');for(const [k,v] of a.facts){let d=el(f,'div');el(d,'span',k);el(d,'b',v)}}
     el(card,'div',a.answer,'ai-prose');
     if(a.rows?.length){let t=el(el(card,'div','','ai-scroll'),'table');let h=el(el(t,'thead'),'tr');for(let name of a.headers)el(h,'th',name);const body=el(t,'tbody');for(let row of a.rows){let tr=el(body,'tr');for(let v of row)el(tr,'td',String(v))}}
     if(a.plot)plot(card,a.plot);
     if(a.inputs&&a.rows?.length===2){
       const f=el(card,'div','','ai-bars');
       for(const [i,unit] of [[2,'credits'],[3,'minutes']]){
         const col=el(f,'div');el(col,'b',i===2?'Cost':'Arrival');
         for(const row of a.rows){
           const line=el(col,'div');el(line,'span',row[0]+' · '+row[i]+' '+unit);
           const bar=el(line,'i');bar.style.width=100*row[i]/Math.max(...a.rows.map(r=>r[i]))+'%';
         }
       }
     }
     if(a.detail?.length){let d=el(card,'details');el(d,'summary','Method and checks');for(let v of a.detail)el(d,'p',v)}
     if(a.refs)el(card,'p',a.refs.join('   ·   '));
     for(const [k,r] of (a.evidence||[]).entries()){
       let d=el(card,'details');el(d,'summary','['+(k+1)+'] '+r.label);el(d,'p',r.excerpt);
       if(r.url?.startsWith('https://web.stanford.edu/')){const link=el(d,'a','Open slide ↗');link.href=r.url;link.target='_blank';link.rel='noopener'}
     }
     const act=el(card,'div','','ai-tools');
     if(a.inputs)button(act,'Open this request in Arena ↗',async()=>{try{await window.RepairArena.apply(a.inputs)}catch(e){$('progress').textContent=e.message}});
     if(a.scenario)button(act,'View replay ↗',async()=>{try{await window.AriaSim.view(a.scenario)}catch(e){$('progress').textContent=e.message}});
     button(act,'Reuse question',()=>{$('q').value=q;$('q').focus()});
   }
   refresh()
 }
 function persist(){try{localStorage.setItem('aria-r1',JSON.stringify(entries));localStorage.setItem('aria-base',JSON.stringify(base))}catch{}}
 async function ask(q,model,force=false){
   if(busy||!q.trim())return;
   busy=true;$('send').disabled=true;$('clear').disabled=true;$('progress').textContent='Checking sources and constraints…';
   try{
     if(force)$('scope').value='All';
     const a=await api(model||{question:q,arena:base??window.RepairArena.read(),context:window.AriaSim.snapshot(),mode:$('mode').value,scope:$('scope').value,history:entries.slice(0,3).reverse().map(x=>x.q)});
     if(a.inputs)base=a.inputs;
     entries.unshift({q,a});entries.length=Math.min(12,entries.length);persist();render();$('q').value='';$('progress').textContent='';
     if($('chat').getBoundingClientRect().bottom<0)$('output').scrollIntoView({block:'start'});
   }catch(e){$('progress').textContent=e.message}finally{busy=false;$('send').disabled=false;$('clear').disabled=false}
 }
 $('chat').onsubmit=e=>{e.preventDefault();ask($('q').value)};
 $('q').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('chat').requestSubmit()}};
 for(const b of document.querySelectorAll('[data-ask]'))b.onclick=()=>ask(b.dataset.ask,null,true);
 $('kind').onchange=()=>{let [d,h]=models[$('kind').value];$('data').value=JSON.stringify(d,null,1);$('hint').textContent=h};$('kind').onchange();
 $('calc').onclick=()=>{try{const kind=$('kind').value,data=JSON.parse($('data').value);ask(kind+' '+JSON.stringify(data),{kind,data})}catch{$('progress').textContent='Check the JSON numbers, commas and brackets.'}};
 $('clear').onclick=()=>{entries=[];base=null;$('scope').value='All';$('q').value='';$('progress').textContent='';window.speechSynthesis?.cancel();persist();render()};
 $('mode').onchange=refresh;
 $('sync').onclick=()=>{base=window.RepairArena.read();persist();refresh();$('progress').textContent='Using a copy of the Arena settings.'};
 $('default').onclick=()=>{base={};persist();refresh();$('progress').textContent='Chat restored to factory defaults.'};
 $('float').onclick=()=>{const arena=location.hash==='#arena';const page=location.hash;if(arena)base=window.RepairArena.read();location.hash='aria';$('scope').value='All';$('q').value=arena?'Explain this team and verify the global optimum.':({'#challenge':'Explain Contract Net.','#lab':'Explain the VCG lecture example.','#reports':'Explain Pareto efficiency.','#hardware':'Explain thermal isolation in REPAIR.','#scenarios':'What is a tick?'})[page]||'Inspect current simulation';setTimeout(()=>$('q').select(),80)};
 for(const id of ['opt','compare'])$(id).onclick=()=>{base=window.RepairArena.read();location.hash='aria';ask(id==='opt'?'Verify the global optimum for this team.':'Compare cost and arrival time for this team.',null,true)};
 $('save').onclick=()=>{
   if(!entries.length){$('progress').textContent='Ask a question first.';return}
   const report=entries.map(({q,a})=>[q,a.tool,a.answer,...(a.headers?[a.headers.join(' | '),...a.rows.map(r=>r.join(' | '))]:[]),...(a.detail||[]),...(a.refs||[]),...(a.evidence||[]).map(x=>x.label+' '+x.url),a.inputs?JSON.stringify(a.inputs):''].join('\n')).join('\n\n------------------\n\n');
   const link=document.createElement('a');link.href=URL.createObjectURL(new Blob(['REPAIR / ARIA\n'+new Date().toISOString()+'\n\n'+report],{type:'text/plain;charset=utf-8'}));link.download='ARIA-report.txt';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000)
 };
 $('mic').onclick=()=>{
   const R=window.SpeechRecognition||window.webkitSpeechRecognition;
   if(!R){$('progress').textContent='This browser has no speech input. Type the question instead.';return}
   if(rec){rec.stop();return}
   rec=new R();rec.lang='en-US';rec.onresult=e=>{$('q').value=e.results[0][0].transcript;$('progress').textContent='Check the transcript before submitting.'};rec.onerror=e=>{$('progress').textContent='Voice input: '+e.error+'. You can type instead.'};rec.onend=()=>{rec=null;$('mic').textContent='Dictate'};rec.start();$('mic').textContent='Stop';$('progress').textContent='Listening in English…'
 };
 window.addEventListener('hashchange',refresh);render();api({status:true}).then(s=>{info=s;refresh()}).catch(()=>{$('status').textContent='Start the local Python server to use ARIA.'})
})();
