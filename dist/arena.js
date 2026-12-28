/* Robot Dispatch Arena — all recommendations come from the Python optimizer. */
'use strict';

(() => {
  const $ = id => document.getElementById('ar-' + id);
  const safe = value => String(value ?? '—').replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[c]);
  const fmt = n => n == null ? '—' : Number(n).toLocaleString('en', {maximumFractionDigits:2});
  const imageURL = filename => 'arena/images/' + encodeURIComponent(filename);
  const keys = ['task','count','deadline','budget','reserve','objective','split'];
  const statuses = ['Available','Busy','Charging'];
  const view = {x:0,y:0,w:1672,h:941};
  let report, prior, mapAsset = '', mapLoaded = false, selected, fleetEdits = {}, partEdits = {};
  let run = 0, pending = false, dirty = false, messageLog = [], playback, drag, initialized = false;
  let invalidEdits = new Set(), questionRun = 0;

  // Optional Uno indicators; never block or alter the optimizer or its UI.
  let indicator = {phase:0, modabbir:false, agenticcore:false};
  let indicatorQueue = Promise.resolve();
  let indicatorPending = 0;
  function sendIndicator() {
    indicatorPending++;
    const body = JSON.stringify(indicator);
    indicatorQueue = indicatorQueue.then(async () => {
      try { await fetch('api/uno/dispatch', {method:'POST', headers:{'Content-Type':'application/json'}, body}); }
      catch (_) { /* optional hardware must not interrupt Arena */ }
      finally { indicatorPending--; }
    });
  }
  function setIndicator(phase, winner) {
    const companies = new Set((winner?.robots ?? []).map(r => r.company));
    indicator = {phase, modabbir:phase===2 && companies.has('modabbir'), agenticcore:phase===2 && companies.has('agenticcore')};
    sendIndicator();
  }
  setInterval(() => { if (initialized && !indicatorPending) sendIndicator(); }, 1000);

  const supplier = id => report.world.companies.find(c => c.id === id);
  const nameFor = id => supplier(id)?.name ?? report.world.factory.name;
  const ids = offer => offer.robots.map(r => r.id).join(' + ');
  const open = () => { if (!initialized) initialize(); if (!report && !pending) solve({}); };

  function viewBox() { $('svg').setAttribute('viewBox', [view.x,view.y,view.w,view.h].join(' ')); }
  function fit() {
    const [w,h] = report?.world.map_size ?? [1672,941];
    Object.assign(view,{x:0,y:0,w,h}); viewBox();
  }

  function clampView() {
    const [w,h] = report.world.map_size;
    view.x = Math.max(0, Math.min(w-view.w, view.x));
    view.y = Math.max(0, Math.min(h-view.h, view.y));
    viewBox();
  }

  function zoom(factor, cx=.5, cy=.5) {
    if (!report) return;
    const [w,h] = report.world.map_size;
    const width = Math.min(w, Math.max(w/4, view.w * factor));
    const height = width * h / w;
    Object.assign(view,{x:view.x+(view.w-width)*cx,y:view.y+(view.h-height)*cy,w:width,h:height});
    clampView();
  }

  function setupMap() {
    const svg = $('svg');
    $('plus').onclick = () => zoom(.75);
    $('minus').onclick = () => zoom(1/.75);
    $('fit').onclick = fit;
    $('full').onclick = async () => {
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else await $('map').requestFullscreen();
      } catch {
        $('status').textContent = 'Fullscreen is unavailable in this browser.';
      }
    };
    svg.addEventListener('pointerdown', e => {
      if (!report || e.target.closest('[data-ar-place]') || e.button !== 0) return;
      drag = {startX:e.clientX,startY:e.clientY,x:view.x,y:view.y,id:e.pointerId};
      svg.setPointerCapture?.(e.pointerId);
    });
    svg.addEventListener('pointermove', e => {
      if (!drag || e.pointerId !== drag.id) return;
      const rect = svg.getBoundingClientRect();
      const scale = Math.max(view.w/rect.width,view.h/rect.height);
      view.x = drag.x - (e.clientX-drag.startX)*scale;
      view.y = drag.y - (e.clientY-drag.startY)*scale;
      clampView();
    });
    for (const event of ['pointerup','pointercancel','lostpointercapture']) {
      svg.addEventListener(event, () => { drag = undefined; });
    }
    svg.addEventListener('wheel', e => {
      if (!e.ctrlKey || !report) return;
      e.preventDefault();
      const box = svg.getBoundingClientRect();
      zoom(e.deltaY > 0 ? 1.2 : .83,(e.clientX-box.left)/box.width,(e.clientY-box.top)/box.height);
    },{passive:false});
    function selectPlace(target) {
      const pin = target.closest('[data-ar-place]');
      if (!pin) return;
      discardInvalid();
      selected = pin.dataset.arPlace;
      if (document.fullscreenElement === $('map')) void document.exitFullscreen().catch(()=>{});
      renderPlace();
      $('location').scrollIntoView?.({block:'nearest',behavior:'smooth'});
      $('close-place').focus();
    }
    svg.addEventListener('click', e => selectPlace(e.target));
    svg.addEventListener('keydown', e => {
      if (['Enter',' '].includes(e.key) && e.target.closest('[data-ar-place]')) {
        e.preventDefault(); selectPlace(e.target);
      }
    });
  }

  function renderMap() {
    const {world,closed,winner,routes} = report;
    const [w,h] = world.map_size;
    const winnerCompanies = new Set(winner?.robots.map(r=>r.company));
    const line = (points,cls,style='') => `<polyline class="${cls}" points="${points.map(p=>p.join(',')).join(' ')}" ${style}/>`;
    const pins = [...world.companies,{id:'factory',...world.factory,color:'#f4b735'}];
    const placement = {modabbir:[-57,-45,-1],agenticcore:[70,43,1],factory:[-64,64,-1]};
    $('svg').innerHTML = `<defs><pattern id="ar-grid" width="48" height="48" patternUnits="userSpaceOnUse"><path d="M48 0H0V48" fill="none" stroke="#d4e0df" stroke-width="1"/></pattern></defs>
      <rect width="${w}" height="${h}" fill="#e8eeeb"/><rect width="${w}" height="${h}" fill="url(#ar-grid)"/>
      <path class="ar-nile" d="M960 940Q989 744 893 627T841 329Q866 246 922 135L926 0" />
      <text x="835" y="630" text-anchor="middle" class="ar-schematic">NILE CORRIDOR</text>
      <text x="835" y="669" text-anchor="middle" class="ar-schematic ar-schematic-sub">Schematic preview · add your map image</text>
      <g id="ar-background"></g>
      ${world.roads.map(r=>line(r.points,`ar-edge ${closed.includes(r.id)?'ar-closed':''}`) +
        (closed.includes(r.id) ? `<text class="ar-closure" x="${r.points[Math.floor(r.points.length/2)][0]}" y="${r.points[Math.floor(r.points.length/2)][1]}">×</text>` : '')).join('')}
      ${Object.entries(routes).filter(([id,path])=>winnerCompanies.has(id)&&path).map(([id,path])=>
        path.legs.map(leg=>line(leg.points,'ar-selected-under')+line(leg.points,'ar-selected',`stroke="${safe(supplier(id).color)}"`)).join('')).join('')}
      ${pins.map(p=>{
        const [x,y] = world.nodes[p.node];
        const [dx,dy,side]=placement[p.id];
        const caption=p.id==='factory'?'Nile Works':p.id==='modabbir'?'Modabbir':'AgenticCore';
        return `<g class="ar-pin" tabindex="0" role="button" data-ar-place="${p.id}" aria-label="${safe(p.name)} · ${safe(world.nodes[p.node][2])}" transform="translate(${x},${y})">
          <circle class="ar-anchor" r="9" fill="${safe(p.color)}"/>
          <line x2="${dx}" y2="${dy}"/>
          <g transform="translate(${dx},${dy})"><circle class="ar-pin-disc" r="19" fill="${safe(p.color)}"/>
          <text y="6" text-anchor="middle">${p.id==='factory'?'F':p.id==='modabbir'?'M':'A'}</text>
          <rect x="${side===1?24:-170}" y="-18" width="146" height="36" rx="10"/>
          <text x="${side===1?97:-97}" y="6" text-anchor="middle">${caption}</text></g></g>`;
      }).join('')}
      <g id="ar-convoy"></g>`;
    const asset = world.map_image;
    if (world.map_available !== false && mapAsset !== asset) {
      mapAsset = asset;
      mapLoaded = false;
      const loader = new Image();
      loader.onload = () => { if (mapAsset===asset) { mapLoaded=true; showMapImage(); } };
      loader.onerror = () => { if (mapAsset===asset) { mapLoaded=false; showMapImage(); } };
      loader.src = imageURL(asset);
    }
    showMapImage();
    viewBox();
  }

  function showMapImage() {
    if (!$('background') || !report) return;
    const [w,h]=report.world.map_size;
    $('background').innerHTML=mapLoaded
      ? `<image href="${safe(imageURL(mapAsset))}" width="${w}" height="${h}" preserveAspectRatio="none"/>`:'';
    $('map-label').textContent=mapLoaded
      ? 'Illustrated map · simulated distances'
      : 'Schematic preview · your map image is optional';
  }

  const readForm = () => ({
    ...Object.fromEntries(keys.map(k=>{
      const field=$(k);
      return [k,field.type==='checkbox'?field.checked:field.type==='number'?field.valueAsNumber:field.value];
    })),
    closed:[...$('roads').querySelectorAll('input:checked')].map(el=>el.value),
    robots:fleetEdits, parts:partEdits
  });
  const setForm = (values) => {
    keys.forEach(k=>{ const field=$(k); if(k==='split') field.checked=values[k]; else field.value=values[k]; });
  };

  function setBusy() {
    const locked=pending || Boolean(playback?.active);
    $('run').disabled=locked || invalidEdits.size>0;
    for(const field of document.querySelectorAll('#ar-form input,#ar-form select,#ar-roads input,#ar-location input,#ar-location select')) {
      field.disabled=locked;
    }
    $('accept').disabled=pending || dirty || !report?.winner || Boolean(playback);
    $('stress').disabled=pending || dirty || !report?.winner || Boolean(playback?.active);
    $('export').disabled=!report || pending || dirty;
  }

  function discardInvalid() {
    if(!invalidEdits.size) return;
    invalidEdits.clear(); markDirty();
  }

  function markDirty() {
    if (playback?.active) return;
    dirty=true; setBusy();
    setIndicator(0);
    $('status').textContent=invalidEdits.size ? 'Correct the highlighted battery or stock value.' :
      'Inputs changed. Run negotiation to refresh the recommendation.';
    $('answer').textContent='Run negotiation again to explain the updated inputs.';
  }

  async function solve(options, keepPrevious=true) {
    if (playback?.active) return;
    const token=++run;
    pending=true; setBusy();
    setIndicator(1);
    $('status').textContent='Comparing supplier offers…';
    try {
      const response=await fetch('api/arena',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(options)});
      const result=await response.json();
      if(!response.ok) throw new Error(result.error ?? 'Unable to calculate the recommendation.');
      if(token!==run) return;
      prior=keepPrevious ? report : undefined;
      const first=!report;
      report=result; playback=undefined; messageLog=[]; dirty=false;
      setIndicator(result.winner ? 2 : 3, result.winner);
      if(first) {
        $('task').innerHTML=Object.entries(report.world.tasks).map(([id,t])=>`<option value="${safe(id)}">${safe(t.name)}</option>`).join('');
        fit();
      }
      setForm(result.options);
      render();
      $('status').textContent=result.winner ? 'Recommendation ready · review and approve dispatch' : result.reason;
      $('dispatch').textContent='';
      $('answer').textContent='Ask about the recommendation, route, or any robot ID.';
    } catch(error) {
      if(token===run) { dirty=true; setIndicator(0); $('status').textContent=error.message; }
    } finally {
      if(token===run){ pending=false; setBusy(); }
    }
  }

  function fleetTable(company, robots) {
    const disabled=playback?.active || pending ? ' disabled' : '';
    return `<div class="ar-table"><table><thead><tr><th>Robot</th><th>Skill</th><th>Battery %</th><th>Availability</th><th>After return</th><th>Decision</th></tr></thead><tbody>
      ${robots.map(r=>{
        const battery=fleetEdits[r.id]?.battery ?? r.battery;
        const state=fleetEdits[r.id]?.state ?? r.state;
        const assigned=playback?.offer.robots.some(robot=>robot.id===r.id);
        return `<tr><th scope="row">${safe(r.id)}</th><td>${safe(r.skill)}</td>
          <td><input data-battery="${r.id}" min="0" max="100" type="number" value="${battery}" aria-label="${r.id} battery"${disabled}></td>
          <td><select data-state="${r.id}" aria-label="${r.id} availability"${disabled}>${statuses.map(s=>`<option${s===state?' selected':''}>${s}</option>`).join('')}</select></td>
          <td>${r.remaining==null?'—':fmt(r.remaining)+'%'}</td>
          <td class="${r.eligible?'ar-good':'ar-warn'}">${assigned?(playback.active?'Dispatched · committed':'Mission completed'):r.eligible?'Eligible':safe(r.reasons.join(' · '))}</td></tr>`;
      }).join('')}</tbody></table></div>`;
  }

  function renderPlace() {
    const box=$('location');
    box.hidden=!selected || !report;
    if(box.hidden) return;
    const c=supplier(selected);
    if(!c) {
      const {factory,nodes,tasks}=report.world;
      box.innerHTML=`<article class="ar-panel"><header class="ar-head"><div><span class="ar-kicker">REQUESTER · ${safe(nodes[factory.node][2])}</span><h2>${safe(factory.name)}</h2></div><button type="button" id="ar-close-place">Close</button></header><p>${safe(tasks[report.options.task].name)} · ${report.roles.length} robots · ${report.options.deadline} min arrival deadline · ${report.options.budget} credits</p></article>`;
    } else {
      const robots=report.world.fleet.filter(r=>r.company===c.id);
      const path=report.routes[c.id];
      const stock=Object.entries(c.parts).map(([part,n])=>`<label>${safe(part)} stock<input data-stock="${safe(part)}" aria-label="${safe(part)} stock" type="number" min="0" max="20" value="${partEdits[c.id]?.[part]??n}"${playback?.active?' disabled':''}></label>`).join('');
      box.innerHTML=`<article class="ar-panel"><header class="ar-head"><div><span class="ar-kicker">SUPPLIER · ${safe(report.world.nodes[c.node][2])}</span><h2>${safe(c.name)}</h2></div><button type="button" id="ar-close-place">Close</button></header>
        <div class="ar-supplier"><div class="ar-photo"><span>${safe(c.name)}<small>Optional company photo</small></span><img id="ar-photo" alt="${safe(c.name)} headquarters" hidden></div>
        <div><p><strong>${robots.filter(r=>r.state==='Available').length}/${robots.length}</strong> available at last evaluation · <strong>${robots.filter(r=>r.eligible).length}</strong> eligible for this request</p><p>${path?`${path.km} km · ${path.minutes} min to the factory`:'No open route to the factory'}</p><div class="ar-fields">${stock}</div></div></div>
        ${fleetTable(c,robots)}</article>`;
      const photo=$('photo');
      photo.onload=()=>{photo.hidden=false;};
      if(c.photo_available!==false)photo.src=imageURL(c.image);
    }
    $('close-place').onclick=()=>{discardInvalid(); box.hidden=true; selected=undefined;};
  }

  function render() {
    const {world,options,winner,combinations,feasible,rounds,offers,initial_offers}=report;
    $('stats').innerHTML=[
      ['Supplier agents',world.companies.length],['Robot agents',world.fleet.length],
      ['Complete teams checked',combinations],['Within budget',feasible]
    ].map(([label,value])=>`<div><span>${label}</span><strong>${fmt(value)}</strong></div>`).join('');
    $('roles').innerHTML=report.roles.map(skill=>`<span>${safe(skill)}</span>`).join('');
    $('roads').innerHTML=world.roads.map(r=>`<label><input type="checkbox" value="${r.id}"${report.closed.includes(r.id)?' checked':''}> ${safe(world.nodes[r.from][2])} ↔ ${safe(world.nodes[r.to][2])}<small>${r.km} km · ${r.minutes} min</small></label>`).join('');
    $('winner').innerHTML=winner
      ? `<div class="ar-result"><span>RECOMMENDED · ${options.objective==='cost'?'LOWEST FEASIBLE COST':'FASTEST FEASIBLE ARRIVAL'}</span><strong>${safe(ids(winner))}</strong><p>${fmt(winner.cost)} credits · ${winner.eta} min until the full team arrives · ${fmt(Math.min(...winner.robots.map(x=>x.remaining)))}% minimum battery after return</p></div>`
      : `<div class="ar-result ar-no"><span>NO FEASIBLE OFFER</span><p>${safe(report.reason)}</p></div>`;
    const initial = Object.fromEntries(initial_offers.map(o=>[o.mix,o]));
    $('offers').innerHTML=offers.length ? `<div class="ar-table"><table><thead><tr><th>Modabbir / AgenticCore</th><th>Team</th><th>Credits</th><th>ETA</th><th>Budget</th></tr></thead><tbody>
      ${offers.map(o=>`<tr${o.mix===winner?.mix?' class="ar-winning"':''}><th scope="row">${o.mix}</th><td>${safe(ids(o))}</td><td>${rounds>1?`<del>${initial[o.mix].cost}</del> `:''}${o.cost}</td><td>${o.eta} min</td><td class="${o.within_budget?'ar-good':'ar-warn'}">${o.within_budget?'Pass':'Over'}</td></tr>`).join('')}</tbody></table></div>` : '<p class="ar-note">No complete team was quoted. Open the supplier cards to see why individual robots were excluded.</p>';
    const prev=prior?.winner;
    $('delta').innerHTML=prior ? `<p class="ar-delta"><strong>Before → After</strong><br>${prev?safe(ids(prev))+' · '+prev.cost+' credits · '+prev.eta+' min':'No feasible offer'} → ${winner?safe(ids(winner))+' · '+winner.cost+' credits · '+winner.eta+' min':'No feasible offer'}</p>` : '';
    renderTimeline(); renderMap(); renderPlace();
  }

  function renderTimeline() {
    $('events').innerHTML=[...report.timeline,...messageLog].map(e=>`<li><span>R${e.round} · ${safe(e.act)}</span><strong>${safe(e.sender)} → ${safe(e.receiver)}</strong><small>${safe(e.note)}</small></li>`).join('');
    if(messageLog.length) $('events').scrollTop=$('events').scrollHeight;
  }

  function question(text) {
    if(!report || dirty || pending) return 'Run the negotiation to answer using the current inputs.';
    const {winner,world,options,routes,offers,rounds,combinations}=report;
    const q=text.toLowerCase();
    const id=q.match(/\b[ma]-?\d{1,2}\b/)?.[0];
    if(id){
      const robot=world.fleet.find(r=>r.id===id[0].toUpperCase()+'-'+id.slice(1).replace('-','').padStart(2,'0'));
      if(!robot) return 'That robot ID is not in this simulation.';
      if(!robot.eligible) return robot.id+' was excluded: '+robot.reasons.join('; ')+
        '. '+(robot.remaining==null?'No return battery estimate is available.':`Estimated battery after return: ${fmt(robot.remaining)}%; required: ${options.reserve}%.`);
      const selected=winner?.robots.find(r=>r.id===robot.id);
      return `${robot.id} is eligible (${robot.skill}, ${robot.eta} min ETA, ${fmt(robot.remaining)}% after return). ${selected?'It is in the recommended team at '+selected.price+' credits.':winner?'It is not in the best complete feasible combination for this objective.':'The current request has no feasible complete team.'}`;
    }
    if(/route|shortest|distance|path|طريق|مسار/.test(q)){
      const requested=world.companies.filter(c=>q.includes(c.id));
      const choices=(requested.length?requested:world.companies).filter(c=>routes[c.id]).sort((a,b)=>routes[a.id].minutes-routes[b.id].minutes);
      if(!choices.length) return 'There is no open route for the requested supplier.';
      return choices.map(c=>{const r=routes[c.id];return `${c.name}: ${r.nodes.map(n=>world.nodes[n][2]).join(' → ')} · ${r.km} km · ${r.minutes} min.`;}).join(' ');
    }
    if(/one supplier|single|alone|all robots|split|شركة واحدة/.test(q)){
      const single=offers.filter(o=>o.within_budget&&o.mix.split('/').includes('0'));
      return single.length ? `Feasible single-supplier offer(s): ${single.map(o=>ids(o)+' at '+o.cost+' credits, '+o.eta+' min').join('; ')}.`
        : 'No single supplier meets all current constraints. If split is disabled, turn it on to test mixed offers.';
    }
    if(/what if|spare|stock|close|change|لو |مخزون/.test(q)) return 'Use What if? to close a road, or open a supplier card to change battery, availability or spare stock. Run negotiation to calculate the new result and compare it with this one.';
    if(/why|who|which|recommend|best|cost|budget|battery|team|optimal|مين|ليه|أفضل|بطاري/.test(q)) {
      if(!winner) return report.reason;
      return `${ids(winner)} is the ${options.objective==='cost'?'lowest-cost':'fastest-arriving'} feasible team after ${rounds} round(s). I compared ${combinations} complete bundles: ${winner.cost} credits, ${winner.eta} min to assemble at the factory, and at least ${fmt(Math.min(...winner.robots.map(r=>r.remaining)))}% battery after return. All requested roles, availability, spare parts, deadline and budget pass.`;
    }
    return 'I can explain this run’s recommendation, routes, single-supplier offers, or an individual robot such as M-08. For new conditions, update the controls and run the optimizer again.';
  }

  async function ask(text) {
    const token=++questionRun;
    const valid=report && !dirty && !pending;
    const battery = text.match(/^what if (?:robot )?([ma]-\d{2})(?:'s)? battery (?:drops to|is|falls to) (\d{1,3})\s*%?\??$/i);
    if(!valid || !battery) {
      $('answer').textContent=question(text);
      return;
    }
    const robotId=battery[1].toUpperCase();
    const charge=Number(battery[2]);
    if(!report.world.fleet.some(r=>r.id===robotId) || charge>100){
      $('answer').textContent='Enter a known robot ID and a battery level from 0 to 100%.';
      return;
    }
    const current=report;
    const options=readForm();
    options.robots={...options.robots,[robotId]:{...options.robots[robotId],battery:charge}};
    $('answer').textContent='Checking this hypothetical without changing the current run…';
    try {
      const response=await fetch('api/arena',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(options)});
      const hypothetical=await response.json();
      if(token!==questionRun || report!==current || dirty || pending) return;
      if(!response.ok) throw new Error(hypothetical.error);
      const describe = r => r.winner ? ids(r.winner)+' · '+r.winner.cost+' credits · '+r.winner.eta+' min' : r.reason;
      const reason=hypothetical.world.fleet.find(r=>r.id===robotId).reasons.join('; ');
      $('answer').textContent=`At ${charge}% battery, ${robotId} ${reason?'is excluded: '+reason:'remains eligible'}. Before: ${describe(current)}. After: ${describe(hypothetical)}.`;
    } catch(error) {
      if(token===questionRun && report===current && !dirty && !pending) $('answer').textContent=error.message;
    }
  }

  function atTime(path, minutes) {
    let left=Math.max(0,minutes);
    for(const leg of path.legs){
      if(left>leg.minutes){left-=leg.minutes;continue;}
      const lengths=leg.points.slice(1).map((p,i)=>Math.hypot(p[0]-leg.points[i][0],p[1]-leg.points[i][1]));
      let distance=(left/leg.minutes)*lengths.reduce((a,b)=>a+b,0);
      for(let i=0;i<lengths.length;i++){
        if(distance>lengths[i]) {distance-=lengths[i];continue;}
        const [a,b]=leg.points.slice(i,i+2);
        const t=lengths[i]?distance/lengths[i]:0;
        return [a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];
      }
    }
    return path.legs.at(-1).points.at(-1);
  }

  function tick(time) {
    if(!playback?.active) return;
    const p=playback;
    if(p.previous!==null) p.minute=Math.min(p.end,p.minute+Math.min(100,time-p.previous)*.025);
    p.previous=time;
    const simMinute=Math.floor(p.minute);
    const stage=p.minute<p.offer.eta?'En route to the factory':p.minute<p.finish?'Working at the factory':
      p.minute<p.end?'Returning to suppliers':'Mission completed';
    $('dispatch').textContent=`${stage} · simulated minute ${simMinute} / ${p.end}`;
    $('convoy').innerHTML=p.offer.robots.map((robot,i)=>{
      const path=report.routes[robot.company];
      const localMinutes=p.minute < p.finish ? p.minute : path.minutes-(p.minute-p.finish);
      const [x,y]=atTime(path,localMinutes);
      const offset=(i-(p.offer.robots.length-1)/2)*14;
      return `<g class="ar-unit" transform="translate(${x+offset},${y-offset})"><circle r="15" fill="${safe(supplier(robot.company).color)}"/><rect x="-10" y="-7" width="20" height="12" rx="3"/><circle cx="-5" cy="7" r="2"/><circle cx="5" cy="7" r="2"/><text y="29" text-anchor="middle">${robot.id}</text></g>`;
    }).join('');
    const append=(act, sender, receiver, note)=>messageLog.push({round:report.rounds,act,sender,receiver,note});
    for(const robot of p.offer.robots){
      if(p.minute>=robot.eta&&!p.arrived.has(robot.id)){
        p.arrived.add(robot.id);
        append('INFORM',robot.id,nameFor('factory'),'Arrived at the factory.');
      }
    }
    if(p.minute>=p.finish&&!p.finished){
      p.finished=true;
      append('INFORM','Execution team',nameFor('factory'),'Task completed. Robots are returning to base.');
    }
    if(p.minute>=p.end){
      p.active=false;
      append('INFORM','Execution team',nameFor('factory'),'All robots returned with the required reserve.');
      setBusy(); renderPlace();
    }
    if(messageLog.length!==p.lastLog){
      p.lastLog=messageLog.length;
      renderTimeline();
    }
    if(p.active) p.frame=requestAnimationFrame(tick);
  }

  function pause() {
    if(!playback?.active) return;
    cancelAnimationFrame(playback.frame);
    playback.frame=null;
    playback.previous=null;
  }

  function dispatch() {
    if(!report?.winner || dirty || pending || playback) return;
    const offer=report.winner;
    const finish=offer.eta+report.world.tasks[report.options.task].minutes;
    playback={offer,finish,end:finish+offer.eta,minute:0,previous:null,active:true,arrived:new Set(),lastLog:0};
    for(const company of report.world.companies){
      const team=offer.robots.filter(r=>r.company===company.id);
      const quoted=report.timeline.some(e=>e.round===report.rounds&&e.act==='PROPOSE'&&e.sender===company.name);
      if(!team.length&&!quoted) continue;
      messageLog.push({round:report.rounds,act:team.length?'ACCEPT_PROPOSAL':'REJECT_PROPOSAL',sender:nameFor('factory'),
        receiver:company.name,note:team.length?'Commit '+team.map(r=>r.id).join(', ')+' at '+team.reduce((a,r)=>a+r.price,0)+' credits.':'Another allocation ranked first.'});
      if(team.length) for(const option of report.offers.filter(o=>o.mix!==offer.mix&&o.robots.some(r=>r.company===company.id))){
        messageLog.push({round:report.rounds,act:'REJECT_PROPOSAL',sender:nameFor('factory'),receiver:company.name,note:'Alternative allocation '+option.mix+' was not selected.'});
      }
    }
    setBusy(); renderPlace(); renderTimeline();
    playback.frame=requestAnimationFrame(tick);
  }

  function exportReport(){
    if(!report || dirty || pending) return;
    const data={schema:'repair-dispatch-arena/1',result:report,previous:prior?.winner??null,dispatch_messages:messageLog};
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
    const link=document.createElement('a');
    link.href=url; link.download='REPAIR_Robot_Dispatch_Arena.json'; link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  function initialize() {
    initialized=true;
    setupMap();
    $('form').addEventListener('submit',e=>{e.preventDefault(); if(!pending && !invalidEdits.size) solve(readForm());});
    $('form').addEventListener('input',markDirty);
    $('roads').addEventListener('change',markDirty);
    $('location').addEventListener('input',e=>{
      if(playback?.active || pending) return;
      const t=e.target;
      if(t.hasAttribute('data-battery')) {
        const value=t.valueAsNumber;
        const key=t.dataset.battery;
        if(!Number.isInteger(value)||value<0||value>100) {invalidEdits.add(key); t.setAttribute('aria-invalid','true'); markDirty(); return;}
        invalidEdits.delete(key); t.removeAttribute('aria-invalid');
        (fleetEdits[key]??={}).battery=value;
      }
      else if(t.hasAttribute('data-state')) (fleetEdits[t.dataset.state]??={}).state=t.value;
      else if(t.hasAttribute('data-stock')){
        const value=t.valueAsNumber;
        const key=selected+':'+t.dataset.stock;
        if(!Number.isInteger(value)||value<0||value>20){invalidEdits.add(key); t.setAttribute('aria-invalid','true'); markDirty(); return;}
        invalidEdits.delete(key); t.removeAttribute('aria-invalid');
        (partEdits[selected]??={})[t.dataset.stock]=value;
      } else return;
      markDirty();
    });
    $('reset').onclick=()=>{
      pause(); playback=undefined; selected=undefined; fleetEdits={}; partEdits={}; invalidEdits.clear(); fit();
      solve({},false);
    };
    $('stress').onclick=()=>{
      if(dirty || pending || !report?.winner || playback?.active) return;
      const robot=report.winner.robots[0].id;
      (fleetEdits[robot]??={}).battery=0;
      solve(readForm());
    };
    $('accept').onclick=dispatch;
    $('export').onclick=exportReport;
    $('ask-form').onsubmit=e=>{ e.preventDefault(); void ask($('question').value.trim()); };
    for(const button of document.querySelectorAll('[data-ar-question]')) {
      button.onclick=()=>{ $('question').value=button.dataset.arQuestion; void ask($('question').value); };
    }
  }

  window.RepairArena={
    read(){return initialized&&report?JSON.parse(JSON.stringify(readForm())):{};},
    async apply(v){
      if(pending||playback?.active)throw Error('Wait for the Arena or reset its animation.');
      if(!initialized)initialize();
      fleetEdits=structuredClone(v.robots||{});partEdits=structuredClone(v.parts||{});invalidEdits.clear();
      await solve(v);if(!dirty)location.hash='arena';
    },
    open(){
    open();
    if(playback?.active&&playback.frame===null) playback.frame=requestAnimationFrame(tick);
  },pause};
})();
