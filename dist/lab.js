/* Course tools use the same server and the same live/replay frame as the map. */
'use strict';
window.RepairLab = (() => {
  const $=id=>document.getElementById(id);
  const teams=['team_1','team_2','team_3','team_4'];
  const names={power:'الكهرباء',water:'المياه',telecom:'الاتصالات'};
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const bi=v=>'<bdi>'+esc(v)+'</bdi>';
  const fmt=v=>v==null?'—':Number(v).toLocaleString('en-US',{maximumFractionDigits:3});
  const list=a=>a?.length?a.map(x=>bi(x)).join(' · '):'—';
  const weak=t=>'<p class="lab-muted">'+esc(t)+'</p>';
  const table=(headers,rows)=>'<div class="table-wrap"><table class="lab-table"><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  let ui, pane='decision', lastStudy=null, studying=false;
  async function preset(name){
    const r=await fetch('data/'+name+'.json');
    if(!r.ok) throw Error('لم يتم تحميل إعدادات التجربة.');
    return r.json();
  }
  const app=()=>ui.state;
  function choosePane(p) {
    pane=p;
    for(const b of document.querySelectorAll('[data-lab-pane]')){
      const active=b.dataset.labPane===p;
      b.setAttribute('aria-pressed',String(active));
      $('lab-'+b.dataset.labPane).hidden=!active;
    }
    render();
  }
  function chooseOptions(id,options,defaultKey) {
    const el=$(id), prev=el.value;
    const key=JSON.stringify(options);
    if(el.dataset.items!==key){
      el.replaceChildren(...options.map(([v,text])=>new Option(text,v)));
      el.dataset.items=key;
      if(options.some(([v])=>v===prev)) el.value=prev;
      else if(options.some(([v])=>v===defaultKey)) el.value=defaultKey;
    }
    return el.value;
  }
  function decision(f) {
    const s=app(), d=f.decisions?.[$('lab-team').value];
    $('lab-range-wrap').hidden=s.mode!=='recording';
    $('lab-range').max=Math.max(0,s.frames.length-1);$('lab-range').value=s.index;
    $('lab-next').disabled=$('lab-ten').disabled=s.mode==='live'?!s.canStep:s.mode!=='recording'||s.index>=s.frames.length-1;
    $('lab-handoff').disabled=$('lab-network').disabled=!s.liveAvailable;
    $('lab-replay').disabled=!s.liveAvailable||s.mode!=='live'||f.tick===0;
    if(!d){
      $('lab-bdi').innerHTML=weak(f.tick===0?'اضغط خطوة واحدة عشان الفريق يستقبل ملاحظاته وياخد أول قرار.':'التسجيل ده سابق لإضافة BDI؛ ابدأ Live أو افتح تسجيلًا جديدًا.');
    } else{
      const b=d.beliefs;
      const card=(title,value)=>'<div class="lab-cell"><h3>'+title+'</h3><p>'+value+'</p></div>';
      $('lab-bdi').innerHTML='<div class="lab-decision-grid">'+card('Beliefs · إيه اللي شايفه؟','الموقع '+bi(b.position)+' · بطارية '+bi(b.battery)+' · '+(b.enabled?'متاح':'متوقف · آخر ملاحظة محلية عند '+bi(b.as_of??'—'))+'<br>المهارات: '+list(b.skills)+'<br>التكليف: '+bi(b.assignment||'—')+' · صلاحيته لحد: '+bi(b.lease_until??'—')+'<br>التقدّم المعروف: '+bi(b.progress??'—')+' · عروض متاحة: '+list((b.offers||[]).map(o=>o.task)))+
        card('Desires · إيه أهدافه؟',list(d.desires))+card('Intention · التزم بإيه؟',bi(d.intention))+'</div>'+
        '<div class="lab-outcome"><strong>'+bi(d.action)+'</strong> · '+bi(d.reason)+'<p>الخطة: '+d.plan.map(bi).join(' ← ')+'</p></div>'+
        '<p class="lab-muted">مراجعة النية: '+(d.reconsideration.length?list(d.reconsideration):'الفريق مستمر على نفس الالتزام.')+'</p>'+
        '<details><summary>الفعل والرسائل الصادرة في Tick '+esc(d.tick)+'</summary><pre>'+esc(JSON.stringify({action:d.action,parameters:d.parameters,mail:d.mail},null,2))+'</pre></details>';
    }
    const messages=(s.data?.messages||[]).slice(0,f.message_cursor).filter(m=>m.protocol==='repair-contract-net/1');
    const taskKeys=[...new Set(messages.map(m=>m.payload?.task_id).filter(Boolean))].sort();
    const task=chooseOptions('lab-task',taskKeys.map(t=>[t,t]),'P-01');
    const selected=messages.filter(m=>m.payload?.task_id===task);
    const convs=[...new Set(selected.map(m=>m.conversation_id))];
    const conv=chooseOptions('lab-conversation',convs.map(c=>[c,c]),convs.at(-1));
    const trace=selected.filter(m=>m.conversation_id===conv);
    const sys=(s.data?.events||[]).slice(0,f.event_cursor).filter(e=>e.data?.conversation_id===conv);
    if(!trace.length){$('lab-protocol').innerHTML=weak('بعد أول إعلان هتظهر المحادثة هنا. التسجيلات القديمة لا تحتوي على غلاف ACL.');return;}
    $('lab-protocol').innerHTML='<p class="lab-muted">'+bi(conv)+' · '+esc(trace.length)+' رسالة · اضغط رسالة لعرض الحقول كاملة.</p><div class="trace-lines">'+trace.map(m=>{
      const delivered=(m.deliveries||[]).filter(x=>x.tick<f.tick);
      const consumed=(m.consumed||[]).filter(x=>x.tick<f.tick);
      const dup=consumed.filter(x=>x.ignored).length;
      const reason=m.payload?.reason;
      const display={...m,deliveries:delivered,consumed};
      return '<details><summary>'+bi('t'+m.sent_tick)+' &nbsp; '+bi(m.sender+' → '+m.receiver)+' &nbsp; <strong>'+bi(m.performative)+'</strong> · '+bi(m.kind)+' · '+(delivered.length?'وصلت '+bi('t'+delivered[0].tick):'في الطريق')+(dup?' <span class="lab-warn">· نسخة مكررة تم تجاهلها ×'+dup+'</span>':'')+(reason?' · '+bi(reason):'')+'</summary><pre>'+esc(JSON.stringify(display,null,2))+'</pre></details>';
    }).join('')+'</div>'+sys.map(e=>weak('t'+e.tick+' · '+e.kind+' · '+e.text)).join('');
  }
  function showRound(r){
    if(!r) return weak('لسه مفيش جولة تخصيص في الخطوة دي.');
    return '<p>السياسة '+bi(r.policy.toUpperCase())+' · الفائزون '+list(r.winners)+' · المنتظرون '+list(r.waiting)+' · الرفاه '+bi(fmt(r.welfare))+'</p>'+
      table(['الفريق','القيمة','العرض','النتيجة','الدفع','صافي المنفعة'],r.rows.map(t=>[bi(t.team),bi(fmt(t.value)),bi(fmt(t.bid)),t.won?'فاز':'انتظر',bi(fmt(t.payment)),bi(fmt(t.utility))]));
  }
  function marketInput(){
    const rows=Array.from($('market-inputs').rows);
    return {slots:Number($('market-slots').value),entries:rows.map((row,i)=>{
      const a=Array.from(row.querySelectorAll('input'),n=>n.valueAsNumber);
      return {team:teams[i],arrived:a[0],priority:a[1],value:a[2],bid:a[3]};
    })};
  }
  async function computeMarket(){
    if(!$('market-form').reportValidity())return;
    const res=await ui.api('lab/market',marketInput());
    $('market-results').innerHTML=table(['الآلية','فائزو العرض الحالي','فائزو العرض الصادق','الرفاه الحقيقي','مجموع الدفعات'],
      res.actual.map((r,i)=>[bi(r.policy.toUpperCase()),list(r.winners),list(res.truthful[i].winners),bi(fmt(r.welfare)),bi(fmt(r.total_payment))]))+
      res.actual.map((r,i)=>'<details'+(r.policy==='vcg'?' open':'')+'><summary>'+bi(r.policy.toUpperCase())+' · المنفعة لكل فريق عند تغيير عرضه</summary>'+
      table(['الفريق','الحالة الحالية','صافي المنفعة الحالية','عند الصدق','فرق المنفعة','الدفعة الحالية'],r.rows.map(t=>{
        const honest=res.truthful[i].rows.find(x=>x.team===t.team);
        return [bi(t.team),t.won?'فاز':'انتظر',bi(fmt(t.utility)),bi(fmt(honest.utility)),bi(fmt(t.utility-honest.utility)),bi(fmt(t.payment))];
      }))+'</details>').join('');
  }
  const metrics={tasks_completed:'مهام مكتملة ↑',services_restored:'خدمات متاحة ↑',service_loss:'فقد الخدمة ↓',energy:'الطاقة ↓',wait_team_ticks:'انتظار الشحن (فريق × خطوة) ↓',work_fairness:'عدالة جهد الإصلاح (Jain) ↑',ticks:'الخطوات',messages:'الرسائل',rejected_proposals:'عروض مرفوضة',refusals:'اعتذار عن عرض',expired_assignments:'تكليف انتهت صلاحيته',duplicate_deliveries:'نسخ مكررة وصلت',violations:'خروقات القواعد',charging_welfare:'رفاه جولات الشحن',grants:'مرات تخصيص شاحن',mean_granted_wait:'متوسط انتظار مَن حصل على شحن',unserved_at_end:'منتظرون في نهاية التجربة'};
  function meanSD(m){return m.n===0?'—':bi(fmt(m.mean)+(m.sd==null?'':' ± '+fmt(m.sd)));}
  function showStudy(r){
    const chosen=$('study-results'), rows=r.policies, namesOf=rows.map(p=>p.policy);
    chosen.innerHTML='<p>تم حساب '+bi(r.run_count)+' تشغيلًا. '+bi(r.seeds[0]+' … '+r.seeds.at(-1))+' · المتوسط ± الانحراف المعياري للعينة.</p>'+
      '<p class="lab-outcome">سياسات Pareto في التجربة دي: '+rows.filter(p=>p.pareto).map(p=>'<span class="lab-chip">'+bi(p.policy)+'</span>').join('')+'</p>'+
      '<p class="lab-muted">المقارنة على متوسطات: المهام والخدمات والعدالة للأعلى؛ فقد الخدمة والطاقة والانتظار للأقل. السياسات المتعادلة لا تستبعد بعضها. تقييم وصفـي للـSeeds المختارة.</p>'+
      table(['المقياس',...namesOf],Object.entries(metrics).map(([k,v])=>[esc(v),...rows.map(p=>meanSD(p.metrics[k]))]))+
      '<details open><summary>وقت عودة كل خدمة</summary><p class="lab-muted">أول إتاحة / آخر عودة استمرت لنهاية التشغيل. المتوسط يُحسب على التشغيلات اللي رجعت فيها الخدمة؛ العدد بين القوسين.</p>'+
      table(['الخدمة',...namesOf],Object.entries(names).map(([s,n])=>[n,...rows.map(p=>{const z=p.services[s];return bi(fmt(z.first_service_tick.mean)+' ('+z.first_service_tick.n+') / '+fmt(z.final_return_tick.mean)+' ('+z.final_return_tick.n+')');})]))+'</details>'+
      '<details><summary>توزيع الشغل والانتظار على الفرق</summary>'+table(['السياسة','الفريق','متوسط المهام المكتملة','خطوات إصلاح فعلية','انتظار الشحن'],rows.flatMap(p=>teams.map(t=>[bi(p.policy),bi(t),meanSD(p.teams[t].completed),meanSD(p.teams[t].work),meanSD(p.teams[t].wait)])))+'</details>';
  }
  async function study(){
    if(studying||!$('study-form').reportValidity())return;
    if(!app().liveAvailable)throw Error('شغّل محرك Python لبدء دراسة.');
    const key=$('study-scenario').value;
    const exp=key==='form'?ui.formExperiment():key==='pressure'?(await preset('charging_pressure')):{scenario:key,config:{max_message_delay:2,duplicate_rate:.1}};
    exp.config={...exp.config,seed:$('study-seed').valueAsNumber};
    const count=$('study-count').valueAsNumber;
    studying=true;$('study-start').disabled=true;$('study-progress').hidden=false;$('study-progress').value=0;
    $('study-status').textContent='جارٍ تجهيز المقارنة…';$('study-save').disabled=true;$('study-results').replaceChildren();lastStudy=null;
    try {
      const job=await ui.api('lab/study',{experiment:exp,seeds:count});
      $('study-progress').max=job.total;
      for(;;){
        const res=await ui.api('lab/study/'+encodeURIComponent(job.id));
        $('study-progress').value=res.done;
        $('study-status').textContent='تم '+res.done+' من '+res.total+' تشغيل.';
        if(res.state==='complete'){lastStudy=res.result;showStudy(lastStudy);$('study-save').disabled=false;break;}
        if(res.state==='error')throw Error(res.error||'تعذّر إكمال الدراسة');
        await new Promise(resolve=>setTimeout(resolve,450));
      }
    } catch(e){$('study-status').textContent=e.message;throw e;}
    finally{studying=false;$('study-start').disabled=false;$('study-progress').hidden=true;}
  }
  function render(){
    if(!ui||!app().frame||app().page!=='lab')return;
    const s=app(), f=s.frame;
    $('lab-source').textContent=(s.mode==='live'?'LIVE':'REPLAY')+' / '+f.summary.scenario.toUpperCase()+' / STEP '+String(f.tick).padStart(3,'0');
    if(pane==='decision')decision(f);
    if(pane==='market'){
      const r=f.depot?.last_round;
      $('live-clearing').innerHTML=(r?'<p class="lab-muted">قرار المخزن في '+bi('t'+r.tick)+'</p>':'')+showRound(r);
      $('market-step').disabled=s.mode==='live'?!s.canStep:s.mode!=='recording'||s.index>=s.frames.length-1;
    }
  }
  function attach(deps){
    ui=deps;
    const listen=(id,fn)=>$(id).addEventListener('click',()=>ui.run(fn));
    for(const b of document.querySelectorAll('[data-lab-pane]'))b.addEventListener('click',()=>choosePane(b.dataset.labPane));
    for(const k of ['lab-conversation','lab-team','lab-task'])$(k).addEventListener('change',render);
    $('lab-range').addEventListener('input',()=>{ui.pause();ui.frame(Number($('lab-range').value));});
    listen('lab-next',ui.advance); listen('lab-ten',()=>ui.jump(10));listen('market-step',()=>ui.jump(10));
    listen('lab-replay',async()=>{ui.pause();ui.replay(await ui.api('export'),'replay',true);});
    listen('lab-network',async()=>{
      await ui.experiment(await preset('protocol_faults'),false);
      await ui.jump(14);
      const late=app().data.messages.find(m=>m.payload?.reason==='LATE_OR_CLOSED');
      if(late){$('lab-task').value=late.payload.task_id;render();$('lab-conversation').value=late.conversation_id;render();}
    });
    listen('lab-handoff',async()=>{
      await ui.experiment({name:'P-01 handoff',scenario:'recovery'},false);
      let ev;
      while(app().canStep&&!ev){await ui.jump(10);ev=app().data.events.find(e=>e.kind==='RECOVERY_PROGRESS'&&e.data.task_id==='P-01');}
      if(ev){
        const rec=await ui.api('export');ui.replay(rec,'replay',true);ui.frame(ev.tick+1);
        $('lab-team').value=ev.actor;$('lab-task').value='P-01';render();
        const cid=app().frame.assignments.find(a=>a.task_id==='P-01')?.auction_id;
        if(cid){$('lab-conversation').value=cid;render();}
      }
    });
    const defaults=[[0,3,20,20],[1,9,14,14],[2,4,8,8],[3,6,3,3]];
    $('market-inputs').innerHTML=defaults.map((a,i)=>'<tr><td>'+bi(teams[i])+'</td>'+a.map((v,j)=>'<td><input aria-label="'+teams[i]+' '+['arrival','priority','true value','bid'][j]+'" type="number" min="0" max="10000" step="0.001" value="'+v+'" required></td>').join('')+'</tr>').join('');
    $('market-form').addEventListener('submit',e=>{e.preventDefault();void ui.run(computeMarket);});
    const bids=()=>Array.from($('market-inputs').rows,r=>r.querySelectorAll('input'));
    listen('market-honest',async()=>{for(const a of bids())a[3].value=a[2].value;await computeMarket();});
    listen('market-inflate',async()=>{for(const a of bids())a[3].value=a[2].value;bids()[2][3].value=Math.min(10000,Math.max(...bids().map(a=>Number(a[2].value)))+5);await computeMarket();});
    listen('market-live',async()=>{await ui.experiment({...await preset('charging_pressure'),charging_policy:$('live-charge').value},false);await ui.jump(5);});
    $('study-form').addEventListener('submit',e=>{e.preventDefault();study().catch(err=>ui.notify(err.message,true));});
    $('study-save').addEventListener('click',()=>{if(lastStudy)ui.download(lastStudy,'REPAIR_Paired_Seeds.json');});
  }
  return {attach,render};
})();

