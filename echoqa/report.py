"""Portable, dependency-free drill-down report for EchoQA runs."""

import json


def render(data: dict) -> str:
    """Serialize untrusted case data as inert JSON, including model-generated text."""
    fields = ("runs", "kills", "fault", "requirements", "singles")
    payload = json.dumps({k: data[k] for k in fields if k in data}, ensure_ascii=False, allow_nan=False)
    return _HTML.replace("__PAYLOAD__", payload.replace("<", "\\u003c"))


_HTML = r"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>EchoQA · 语音设备回归报告</title>
<style>
*{box-sizing:border-box}
:root{--ink:#142344;--muted:#566781;--line:#dce3ef;--accent:#314ad7;--ok:#007955;--bad:#bb3924}
body{margin:0;background:#f4f6fb;color:var(--ink);font:14px/1.6 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1280px;margin:auto;padding:26px 4%}
header,.flex,nav,section,.tabs{display:flex;align-items:center;gap:12px}
header,.flex{justify-content:space-between}
header{padding-bottom:18px;border-bottom:1px solid var(--line)}
.logo{font-size:21px;letter-spacing:-.8px;font-weight:800}
svg{vertical-align:middle;margin-right:8px}
small,.hint,footer{color:var(--muted);font-size:13px}
h1{font-size:28px;letter-spacing:-1px;margin:24px 0 4px}
h2{font-size:18px;margin:8px 0}
h3{font-size:14px;margin:19px 0 7px}
p{margin:0}
button,select,input{color:inherit;background:white;border:1px solid var(--line);font:inherit;border-radius:9px;padding:7px 12px;min-width:0}
button,select,summary{cursor:pointer}
button:hover,select:hover{border-color:var(--accent)}
:focus-visible{outline:3px solid #88afff;outline-offset:-3px}
nav{margin:20px 0;align-items:stretch}
nav button{flex:1;text-align:left;padding:16px 20px;border-radius:14px}
nav button[aria-pressed=true]{box-shadow:inset 0 0 0 1px var(--accent);border-color:var(--accent);background:#fdfdff}
nav button[aria-pressed=true] strong{color:var(--accent)}
.num,code,pre{font-family:Consolas,monospace}
.num{font-size:27px;font-weight:bold;line-height:1.3}
.bar{display:block;background:#ed7157;height:6px;border-radius:9px;overflow:hidden;margin:11px 0}
#mutants{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin-bottom:16px}
#mutants button{font-size:13px;padding:4px 10px}
#mutants button[aria-pressed=true]{background:var(--accent);color:white}
.bar i{display:block;height:100%;background:#10aa83}
.ok{color:var(--ok)}
.bad{color:var(--bad)}
section{flex-wrap:wrap;margin-bottom:12px}
.tabs{gap:3px;border:1px solid var(--line);background:white;padding:3px;border-radius:10px}
.tabs button{border:0;padding:5px 13px}
.tabs button[aria-pressed=true]{color:white;background:var(--ink)}
input{flex:1;min-width:170px}
#grid{display:grid;grid-template-columns:40% 60%;border:1px solid var(--line);border-radius:14px;background:white;overflow:hidden}
#list{max-height:690px;overflow:auto;border-right:1px solid var(--line)}
#list button{width:100%;border-radius:0;border:0;border-bottom:1px solid var(--line);text-align:left;padding:13px 20px}
#list button:hover{background:#f8faff}
#list button[aria-pressed=true]{background:#eef1ff;box-shadow:inset 4px 0 var(--accent)}
#list b{display:block;margin-top:4px;font-size:15px}
article{padding:20px 24px;min-width:0;max-height:690px;overflow:auto}
button,article{overflow-wrap:anywhere}
pre{font-size:13px;background:#f3f6fc;border-radius:8px;white-space:pre-wrap;padding:12px;margin:6px 0}
#diff pre{background:#fff2ef;color:#92280e}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
details{margin-top:16px}
summary{font-weight:600}
details pre{color:#c6f3eb;background:#152443}
footer{text-align:center;padding:20px}
@media(max-width:750px){
nav{gap:5px}nav button{padding:10px 7px;font-size:13px}
nav .flex{display:block}.num{display:block;font-size:20px}
#grid,.pair{display:block}
#list{max-height:222px;border-bottom:2px solid var(--line)}
article{padding:15px;max-height:none}
h1{font-size:23px}section{gap:6px}.tabs button{padding:5px 8px}
}
</style>
<main>
<header><div class="logo"><svg width="33" height="33" viewBox="0 0 32 32" aria-hidden="true">
<rect width="32" height="32" rx="9" fill="#314ad7"/>
<path stroke="#fff" stroke-width="2.4" stroke-linecap="round" d="M6 15v2m5-7v12m5-16v20m5-14v8m5-5v2"/>
</svg>EchoQA</div><small>IoT 语音控制　/　模拟环境</small></header>
<h1>语音设备回归报告</h1>
<p class="hint" id="overview"></p>
<nav aria-label="选择测试阶段"></nav>
<div id="mutants"></div>
<section aria-label="筛选用例">
<div class="tabs" aria-label="结果"></div>
<select aria-label="场景分类"></select>
<input type="search" aria-label="搜索用例" placeholder="搜索编号、指令、标题或缺陷">
<small id="count" aria-live="polite"></small>
</section>
<div id="grid"><div id="list"></div><article aria-live="polite"></article></div>
<footer>EchoQA　·　模拟执行结果仅反映本次用例集的表现</footer>
<noscript>请启用 JavaScript 查看报告。</noscript>
</main>
<script type="application/json" id="payload">__PAYLOAD__</script>
<script>
'use strict';
const $ = selector => document.querySelector(selector);
function add(parent, tag, text='', cls=''){
  const item=document.createElement(tag);
  item.textContent=text;
  item.className=cls;
  parent.append(item);
  return item;
}
const {runs,kills={},fault:injected,requirements=[],singles={}}=JSON.parse($('#payload').textContent);
const names={baseline:'基线验证',faulty:'故障注入',fixed:'关闭注入复测'};
const [base, fault, fix]=['baseline','faulty','fixed'].map(p=>runs.find(r=>r.profile===p));
const failed=r=>r.results.filter(t=>!t.passed);
let run=runs.find(r=>failed(r).length)||runs[0], mode=0, current=null, mutation='';
const search=$('input'), category=$('select'), list=$('#list'), detail=$('article');
function button(group,label,active,fn){
  const btn=add(group,'button',label);
  btn.setAttribute('aria-pressed',String(active));
  btn.onclick=fn;
  return btn;
}
function summary(){
  let caption='选择测试阶段和用例，查看断言与执行轨迹。';
  if(base&&fault&&fix){
    const ids=r=>new Set(r.results.filter(t=>t.passed).map(t=>t.id));
    const before=ids(base), after=ids(fix);
    const found=failed(fault).filter(t=>before.has(t.id));
    const recovered=found.filter(t=>after.has(t.id));
    caption='四项组合注入后有 '+found.length+' 条失败，关闭注入后其中 '+recovered.length+' 条恢复。下方可切换到单项注入记录。';
    if(mutation)caption='独立注入 '+mutation+' · 仅展示该故障导致的失败记录。上方阶段统计对应完整测试集。';
  }
  $('#overview').textContent=(injected?'注入故障 '+injected+'。':'')+caption;
  for(const r of runs){
    const n=r.results.length, f=failed(r).length;
    const pct=n?(n-f)*100/n:0;
    const card=button($('nav'),'',r===run,()=>{
      run=r;mutation='';mode=0;category.value='';current=null;search.value='';
      init();
    });
    const head=add(card,'div','','flex');
    add(head,'strong',names[r.profile]||r.profile);
    add(head,'span',n?(Math.floor(pct*10)/10)+'%':'—','num');
    add(add(card,'span','','bar'),'i').style.width=pct+'%';
    const foot=add(card,'div','','flex');
    add(foot,'small',(n-f)+' / '+n+' 通过');
    add(foot,'span',f+' 失败',f?'bad':'ok');
  }
}
function init(){
  $('nav').replaceChildren();summary();
  const panel=$('#mutants'), entries=Object.entries(kills);
  panel.replaceChildren();
  if(entries.length){
    const detected=entries.filter(([,ids])=>ids.length).length;
    add(panel,'strong',requirements.length+' 项需求 · 单项故障检出 '+detected+'/'+entries.length);
    const labels={double_apply:'重复执行',volume_overflow:'音量越界',wrong_room:'房间误控',offline_write:'离线写入',
      ac_off_noop:'空调关机失效',preset_reset:'预设丢失',mute_stuck:'静音锁死',stereo_crosstalk:'灯具串扰',
      stale_timeout:'超时补发',offline_flush:'离线补发',limit_wrap:'音量回绕',sticky_room:'错误沿用房间'};
    for(const [key,ids] of entries){
      const btn=button(panel,(labels[key]||key)+' · '+ids.length+' 条',mutation===key,()=>{
        mutation=mutation===key?'':key;
        run=mutation&&singles[key]?{profile:key,results:singles[key]}:fault||runs[0];
        mode=0;search.value='';init();
      });
      btn.title=key+' · 点击筛选单独注入该故障时能检出的用例';
    }
  }
  category.replaceChildren(new Option('全部场景',''));
  for(const c of new Set(run.results.map(t=>t.category))) category.add(new Option(c,c));
  update();
}
function update(){
  const query=search.value.trim().toLowerCase();
  const rows=run.results.filter(t=>
    (!mutation||kills[mutation].includes(t.id))&&
    (!mode||(mode===1?!t.passed:t.passed))&&
    (!category.value||t.category===category.value)&&
    JSON.stringify([t.id,t.title,t.defect,t.steps]).toLowerCase().includes(query)
  ).sort((a,b)=>Number(a.passed)-Number(b.passed));
  $('.tabs').replaceChildren();
  ['全部','失败','通过'].forEach((s,i)=>button($('.tabs'),s,i===mode,()=>{mode=i;update()}));
  $('#count').textContent=rows.length+' 条用例';
  list.replaceChildren();
  list.scrollTop=0;
  current=rows[0];
  for(const t of rows){
    const row=button(list,'',current===t,()=>{
      current=t;
      for(const item of list.children) item.setAttribute('aria-pressed',String(item===row));
      inspect();
    });
    const head=add(row,'div','','flex');
    add(head,'small',t.id+' · '+t.category);
    add(head,'span',t.passed?'✓ 通过':'× 失败',t.passed?'ok':'bad');
    add(row,'b',t.title);
  }
  inspect();
}
function inspect(){
  const t=current;
  detail.replaceChildren();detail.scrollTop=0;
  if(!t){add(detail,'p','没有匹配的用例，请调整筛选条件。','hint');return;}
  const pretty=v=>JSON.stringify(v,null,2);
  add(detail,'code',[t.id,t.source,t.defect?'关联缺陷 '+t.defect:''].filter(Boolean).join('　'),'hint');
  add(detail,'h2',t.title);
  const history=(mutation?[base,run,fix].filter(Boolean):runs).map(r=>{
    const match=r.results.find(x=>x.id===t.id);
    return (names[r.profile]||r.profile)+' '+(!match?'未执行':match.passed?'✓':'×');
  });
  add(detail,'p',history.join('　→　'),'hint');
  if(!t.passed){
    const delta=[];
    function diff(a,b,path){
      if(a===b)return;
      if(a&&b&&typeof a==='object'&&typeof b==='object'&&Array.isArray(a)===Array.isArray(b)){
        for(const k of Object.keys(a))diff(a[k],b[k],path+'.'+k);
      }else delta.push(path+'   '+pretty(a)+' → '+pretty(b));
    }
    diff(t.expected,t.actual,'$');
    if(delta.length){
      const block=add(detail,'div');block.id='diff';
      add(block,'h3','断言差异（预期 → 实际）','bad');
      add(block,'pre',delta.join('\n'));
    }
  }
  add(detail,'h3','执行步骤'+(t.checked?' · 当前断言位于第 '+t.checked+' 步':''));
  t.steps.forEach((s,i)=>{
    const value=s.request||s;
    const label=t.checked&&i>=t.checked?'未执行 · ':'';
    add(detail,'pre',(i+1)+'. '+label+(typeof value==='string'?value:JSON.stringify(value)));
  });
  const pair=add(detail,'div','','pair');
  for(const [label,value] of [['预期结果',t.expected],['实际结果',t.actual]]){
    const panel=add(pair,'div');
    add(panel,'h3',label);add(panel,'pre',pretty(value));
  }
  const trace=add(detail,'details');
  add(trace,'summary','执行轨迹 · '+t.trace.length+' 条记录');
  add(trace,'pre',pretty(t.trace));
}
search.oninput=category.onchange=update;
if(run)init();else $('#overview').textContent='暂无测试记录。';
</script>
</html>
"""
