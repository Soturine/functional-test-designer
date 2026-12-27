const CONFIG=JSON.parse(document.getElementById('report-config').textContent);
const q=id=>document.getElementById(id);
const controls=['search','status-filter','priority-filter','family-filter','feature-filter'].map(q);
const groupEls=[...document.querySelectorAll('.tc-group')];
const tcTemplates=[...document.querySelectorAll('template.tc-template')];
const tcTemplateById={};
tcTemplates.forEach(t=>tcTemplateById[t.dataset.id]=t);
const reqTemplates=[...document.querySelectorAll('template.req-template')];
const POS_OF=CONFIG.modal_of;
const PAGE_LABEL=CONFIG.modal_page;
const TC_COUNT_SUFFIX=CONFIG.tc_count_suffix;

function matchesTemplate(tpl){
  const term=q('search').value.trim().toLocaleLowerCase();
  const status=q('status-filter').value,priority=q('priority-filter').value,family=q('family-filter').value,feature=q('feature-filter').value;
  return (!term||tpl.dataset.search.includes(term))
    &&(!status||tpl.dataset.status===status||(status==='BLOCKED'&&tpl.dataset.status.startsWith('BLOCKED')))
    &&(!priority||tpl.dataset.priority===priority)
    &&(!family||tpl.dataset.family===family)
    &&(!feature||tpl.dataset.features.split(' ').includes(feature));
}
function matchesId(id){const tpl=tcTemplateById[id];return tpl?matchesTemplate(tpl):false;}
function reqPageTcIds(reqTpl){return [...reqTpl.content.querySelectorAll('.tc-row')].map(li=>li.dataset.id);}

// A card counts the unique cases on its whole-group page, whatever view it belongs to.
function groupCaseIds(familyId){
  const all=reqTemplates.find(t=>t.dataset.family===familyId&&t.dataset.scope==='all');
  return all?reqPageTcIds(all):[];
}
function activeView(){return document.querySelector('.case-view:not([hidden])');}
function applyFilters(){
  let visibleGroups=0;
  const view=activeView();
  groupEls.forEach(group=>{
    const matched=groupCaseIds(group.dataset.family).filter(matchesId);
    const countEl=group.querySelector('.tc-count');
    if(countEl)countEl.textContent=matched.length;
    const show=matched.length>0;
    group.hidden=!show;
    if(show&&(!view||view.contains(group)))visibleGroups+=1;
    const openBtn=group.querySelector('.open-group');
    if(openBtn)openBtn.disabled=matched.length===0;
  });
  q('no-results').hidden=visibleGroups!==0;
}
controls.forEach(control=>control.addEventListener(control.id==='search'?'input':'change',applyFilters));
document.querySelectorAll('.view-tab').forEach(tab=>tab.addEventListener('click',()=>{
  document.querySelectorAll('.view-tab').forEach(t=>t.setAttribute('aria-selected',String(t===tab)));
  document.querySelectorAll('.case-view').forEach(v=>{v.hidden=v.dataset.view!==tab.dataset.view;});
  applyFilters();
}));

const flowModal=q('flow-modal');const flowCanvas=q('flow-modal-canvas');
function closeFlowModal(){if(flowModal.open)flowModal.close();flowCanvas.replaceChildren();document.body.classList.remove('modal-open');}
document.addEventListener('click',event=>{
  const button=event.target.closest('.expand-flow');
  if(!button)return;
  const container=q(button.dataset.flowTarget);
  const svg=container&&container.querySelector('svg');
  if(!svg)return;
  flowCanvas.replaceChildren(svg.cloneNode(true));
  flowModal.showModal();
  document.body.classList.add('modal-open');
});
flowModal.querySelector('.modal-close').addEventListener('click',closeFlowModal);
flowModal.addEventListener('click',event=>{if(event.target===flowModal)closeFlowModal();});
flowModal.addEventListener('close',closeFlowModal);

// The modal navigates authoritative requirement identifiers, one page at a time.
// Each page's Test Case rows are an accordion: a row's full body is cloned from its
// own global tc-template only the first time it is opened, and stays hidden, never
// removed, once collapsed again.
const tcModal=q('tc-modal');
const tcState={familyId:null,pages:[],index:0,opener:null};

function renderNoMatches(){
  q('tc-modal-body').replaceChildren();
  const empty=document.createElement('p');
  empty.className='empty';
  empty.textContent=CONFIG.no_filter_results;
  q('tc-modal-body').appendChild(empty);
  q('tc-modal-title').textContent='';
  q('tc-modal-count').textContent='';
  q('tc-position').hidden=true;q('tc-prev').hidden=true;q('tc-next').hidden=true;
}

function renderCurrentPage(){
  const page=tcState.pages[tcState.index];
  if(!page){renderNoMatches();return;}
  const clone=page.tpl.content.cloneNode(true);
  clone.querySelectorAll('.tc-row').forEach(li=>{li.hidden=!page.matchedIds.includes(li.dataset.id);});
  const emptyMsg=clone.querySelector('.req-page-empty');
  if(emptyMsg)emptyMsg.hidden=page.matchedIds.length>0;
  const countValue=clone.querySelector('.req-page-count-value');
  if(countValue)countValue.textContent=page.matchedIds.length;
  q('tc-modal-body').replaceChildren(clone);
  const isAll=page.scope==='all';
  q('tc-modal-title').textContent=isAll||page.key===page.title?page.title:(page.key+' — '+page.title);
  q('tc-modal-count').textContent=page.matchedIds.length+' '+TC_COUNT_SUFFIX;
  const single=tcState.pages.length<=1;
  q('tc-position').hidden=single;q('tc-prev').hidden=single;q('tc-next').hidden=single;
  q('tc-page-select').parentElement.hidden=single;
  q('tc-page-select').value=String(tcState.index);
  if(!single)q('tc-position').textContent=PAGE_LABEL+' '+(tcState.index+1)+POS_OF+tcState.pages.length;
  q('tc-prev').disabled=tcState.index===0;
  q('tc-next').disabled=tcState.index===tcState.pages.length-1;
}

function openGroup(familyId,opener){
  const pages=reqTemplates.filter(t=>t.dataset.family===familyId).map(t=>{
    const tcIds=reqPageTcIds(t);
    return {tpl:t,key:t.dataset.key,title:t.dataset.title,scope:t.dataset.scope,tcIds:tcIds,matchedIds:tcIds.filter(matchesId)};
  }).filter(p=>p.matchedIds.length>0);
  // Page 0 is always the whole family ("all"), so the modal opens on every unique TC
  // the card counts; the identifier pages after it are refinements, never the default.
  tcState.familyId=familyId;tcState.pages=pages;tcState.index=0;tcState.opener=opener;
  q('tc-page-select').replaceChildren(...pages.map((p,i)=>{
    const option=document.createElement('option');option.value=String(i);
    option.textContent=p.key+' ('+p.matchedIds.length+')';return option;
  }));
  renderCurrentPage();
  tcModal.showModal();
  document.body.classList.add('modal-open');
}
document.querySelectorAll('.open-group').forEach(button=>button.addEventListener('click',()=>{
  openGroup(button.dataset.family,button);
}));
q('tc-prev').addEventListener('click',()=>{if(tcState.index>0){tcState.index-=1;renderCurrentPage();}});
q('tc-next').addEventListener('click',()=>{if(tcState.index<tcState.pages.length-1){tcState.index+=1;renderCurrentPage();}});
q('tc-page-select').addEventListener('change',event=>{tcState.index=Number(event.target.value)||0;renderCurrentPage();});

// Accordion: opening a TC row clones its full body from the global template exactly
// once; closing only hides it. Several rows may stay open at once.
q('tc-modal-body').addEventListener('click',event=>{
  const toggle=event.target.closest('.tc-row-toggle');
  if(!toggle)return;
  const row=toggle.closest('.tc-row');
  const body=row.querySelector('.tc-row-body');
  const expanded=toggle.getAttribute('aria-expanded')==='true';
  if(!expanded&&!body.dataset.materialized){
    const tpl=tcTemplateById[row.dataset.id];
    if(tpl)body.appendChild(tpl.content.cloneNode(true));
    body.dataset.materialized='1';
  }
  toggle.setAttribute('aria-expanded',String(!expanded));
  body.hidden=expanded;
});

function closeTcModal(){if(tcModal.open)tcModal.close();document.body.classList.remove('modal-open');}
q('tc-modal-close').addEventListener('click',closeTcModal);
tcModal.addEventListener('click',event=>{if(event.target===tcModal)closeTcModal();});
tcModal.addEventListener('close',()=>{if(tcState.opener)tcState.opener.focus();});
tcModal.addEventListener('keydown',event=>{
  const tag=(document.activeElement&&document.activeElement.tagName)||'';
  if(['INPUT','SELECT','TEXTAREA'].includes(tag))return;
  if(event.key==='ArrowLeft'&&!q('tc-prev').hidden){event.preventDefault();q('tc-prev').click();}
  if(event.key==='ArrowRight'&&!q('tc-next').hidden){event.preventDefault();q('tc-next').click();}
});

applyFilters();

// A mark on the map or on a card opens that test, already expanded.
function openCase(id,opener){
  const family=opener.closest('.tc-group')?.dataset.family||tcTemplateById[id].dataset.family;
  if(!matchesId(id)){controls.forEach(c=>{c.value='';});applyFilters();}
  openGroup(family,document.querySelector('.open-group[data-family="'+CSS.escape(family)+'"]'));
  const row=[...q('tc-modal-body').querySelectorAll('.tc-row')].find(li=>li.dataset.id===id);
  if(row){row.querySelector('.tc-row-toggle').click();row.scrollIntoView({block:'start'});}
}
const marks=[...document.querySelectorAll('i[data-case]')];
document.querySelectorAll('.map i').forEach((mark,i)=>{mark.style.animationDelay=Math.min(i*28,900)+'ms';});
document.addEventListener('click',event=>{
  const mark=event.target.closest('i[data-case]');
  if(mark)openCase(mark.dataset.case,mark);
  const link=event.target.closest('a[href^="#"]');
  if(!link)return;
  if(link.dataset.status){q('status-filter').value=link.dataset.status;applyFilters();}
  const target=q(link.getAttribute('href').slice(1));
  const folded=target&&target.querySelector(':scope>details');
  if(folded)folded.open=true;
});
const showMarks=()=>marks.forEach(mark=>mark.classList.toggle('off',!matchesId(mark.dataset.case)));
controls.forEach(control=>control.addEventListener(control.id==='search'?'input':'change',showMarks));
document.querySelectorAll('a[data-status]').forEach(link=>link.addEventListener('click',()=>setTimeout(showMarks)));
q('theme').addEventListener('change',event=>{
  if(event.target.value)document.documentElement.dataset.theme=event.target.value;
  else delete document.documentElement.dataset.theme;
});
const links=new Map([...document.querySelectorAll('nav a')].map(a=>[a.getAttribute('href').slice(1),a]));
const watcher=new IntersectionObserver(entries=>entries.forEach(entry=>{
  if(!entry.isIntersecting||!links.has(entry.target.id))return;
  links.forEach(a=>a.removeAttribute('aria-current'));
  links.get(entry.target.id).setAttribute('aria-current','true');
}),{rootMargin:'-30% 0px -60% 0px'});
document.querySelectorAll('main>section').forEach(section=>watcher.observe(section));
addEventListener('beforeprint',()=>document.querySelectorAll('main details').forEach(d=>{d.open=true;}));
