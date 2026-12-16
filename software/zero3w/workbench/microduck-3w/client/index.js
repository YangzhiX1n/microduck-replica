import React from 'react'

// Stored inside the plugin package, generated from the upstream test fixture.
const fixture = {"t":"state","robotd_ok":true,"mode":"motion","phase":"control","posture":"holding","build":"1fa8438-feetech-ft6-control.43","robotd_age_ms":125,"battery":{"pct":58.772331266259314,"volts":7.5403573002601485},"servos":{"online":15,"total":15},"imu":{"status":"ok"},"loop":{"hz":50.036343554754325,"target":50.0},"estop":{"state":"ready","why":""}}
function normalize(s) {
  if (s?.t !== 'state' || typeof s.robotd_ok !== 'boolean') throw Error('unsupported')
  const num = (n, max, integer = false) => typeof n === 'number' && Number.isFinite(n)
    && n >= 0 && n <= max && (!integer || Number.isInteger(n)) ? n : null
  const pick = (table,key) => typeof key === 'string' && Object.hasOwn(table,key) ? table[key] : '未知'
  const posture = pick({holding:'保持姿态', policy:'策略中', walking:'行走中', limp:'卸力姿态',
    homing:'回中', sitting:'坐姿', commissioning:'标定中', servo_session:'舵机会话',
    starting:'启动中', absent:'未连接'},s.posture)
  const estop = pick({ready:'可请求卸力', confirmed:'已确认卸力', pending:'卸力待确认', unavailable:'卸力不可用'},s.estop?.state)
  const online = num(s.servos?.online, 15, true)
  const total = num(s.servos?.total, 15, true)
  const pct = num(s.battery?.pct, 100)
  const hz = num(s.loop?.hz, 1000)
  const imu = pick({ok:'正常', frozen:'冻结', missing:'缺失', unverified:'方向待核'},s.imu?.status)
  const age = num(s.robotd_age_ms, 86400000, true)
  const notices = []
  if (!s.robotd_ok || age === null || age > 1500) notices.push('主程序未连接或读数过期')
  if (s.mode!=='motion' || s.phase!=='control') notices.push('未处于运动控制阶段')
  if (online!==15 || total!==15) notices.push('未确认 15 颗舵机在线')
  if (imu!=='正常') notices.push('IMU 需核对')
  if (pct===null || !hz || posture==='未知' || estop==='未知') notices.push('快照信息不全')
  if (s.estop?.state==='pending' || s.estop?.state==='unavailable') notices.push('卸力状态需核对')
  return {posture, estop, online, total, pct, hz, imu, notices}
}

function mount(root, query) {
  // The HTML is fixed. All imported values below go to textContent after projection.
  root.innerHTML = '<div class="mdx"><div class="mdx-inner">' +
    '<header><div class="mdx-brand"><svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true">' +
    '<rect width="44" height="44" rx="13" fill="#123e38"/><path d="M10 27c0-7 5-14 13-14s11 6 10 14v4H10z" fill="#e0f6c9"/>' +
    '<path d="M28 24h8q4 0 1 4l-9 1z" fill="#ffb34b"/><circle cx="25" cy="20" r="2.6" fill="#163b35"/><path d="M17 14l-2-4m6 3 1-5" stroke="#e0f6c9" stroke-width="2.4" stroke-linecap="round"/></svg>' +
    '<div><div class="mdx-eyebrow">MICRODUCK &nbsp; / &nbsp; ZERO 3W</div><h1>小鸭任务台</h1></div></div>' +
    '<div class="mdx-actions"><span class="mdx-pill">只读预演</span><button type="button" data-import>导入快照</button>' +
    '<input hidden type="file" accept=".json,application/json"><button type="button" data-reset>恢复示例</button></div></header>' +
    '<p data-error role="alert" hidden></p><section class="mdx-metrics" aria-label="历史状态"></section>' +
    '<div class="mdx-source"><span data-source></span><span data-note></span></div>' +
    '<div class="mdx-layout"><section class="mdx-view"><div class="mdx-line"><h2>目标选择</h2><span>手绘示例 · 无视频输入</span></div>' +
    '<div class="mdx-scene"><svg role="img" aria-label="左侧纸团，中间水瓶，右侧小球。固定示意图，无实时相机。" viewBox="0 0 640 362">' +
    '<rect width="640" height="362" fill="#173d3c"/><path d="M0 0H640V85L0 95Z" fill="#102e30"/>' +
    '<g stroke="#6f9f90" stroke-width="1" opacity=".25">' +
    Array.from({length:19},(_,i)=>'<path d="M'+(i*43-67)+' 90L'+(i*118-742)+' 362"/>').join('') +
    '<path d="M0 91H640 M0 107H640 M0 128H640 M0 155H640 M0 194H640 M0 248H640 M0 320H640"/></g>' +
    '<path d="M17 48V17H48 M592 17H623V48 M623 314V345H592 M48 345H17V314" fill="none" stroke="#afd2bb" stroke-width="2"/>' +
    '<path d="M320 90V340M283 276H357" stroke="#b0d7c6" opacity=".5" stroke-dasharray="5 7"/>' +
    '<g fill="#b8d7cc" font-family="monospace" font-size="14"><text x="33" y="42">SIM / 01</text><text x="608" y="42" text-anchor="end">FOV PREVIEW</text></g>' +
    '<g data-object="paper" transform="translate(159 241)"><ellipse cx="4" cy="32" rx="65" ry="12" fill="#082627" opacity=".65"/>' +
    '<path fill="#ebece0" d="M-47 0L-31-24 -10-20 5-33 37-19 46 9 27 29 -16 34 -42 26Z"/>' +
    '<path fill="#bacfc9" d="M-47 0L-13 8 -10-20 11 0 37-19 26 10 46 9 27 29 -16 34Z"/>' +
    '<path fill="#95b2ae" d="M-47 0L-24 23 -13 8 -16 34 -42 26ZM26 10L11 0 -1 26 27 29Z"/></g>' +
    '<g data-object="bottle" transform="translate(320 146)"><ellipse cy="48" rx="40" ry="8" fill="#082627" opacity=".5"/>' +
    '<path d="M-10-48H10V-35Q26-25 25-15V37Q25 52 0 51Q-25 52-25 37V-15Q-26-25-10-35Z" fill="#80c6cf"/>' +
    '<rect x="-12" y="-55" width="24" height="12" rx="3" fill="#498aab"/><path d="M-25-9Q0-3 25-9V21Q0 27-25 21Z" fill="#e3eddf"/>' +
    '<path d="M-16-17V36" stroke="#fff" stroke-width="5" opacity=".4" stroke-linecap="round"/></g>' +
    '<g data-object="ball" transform="translate(495 221)"><ellipse cy="40" rx="53" ry="9" fill="#082627" opacity=".55"/>' +
    '<circle r="41" fill="#ec8136"/><circle cx="-5" cy="-6" r="34" fill="#fbb652"/>' +
    '<path d="M-34-23Q5-16 23 34M6-40Q-9-4-40 8" stroke="#fff0bf" fill="none" stroke-width="5"/></g>' +
    '</svg><div data-boxes></div><span data-lost hidden>未找到当前目标</span></div>' +
    '<div class="mdx-options" role="group" aria-label="选择目标"></div>' +
    '<label class="mdx-switch"><input type="checkbox" data-missing>模拟所选目标丢失</label></section>' +
    '<section class="mdx-plan"><div class="mdx-line"><h2>任务预演</h2><span>不会执行动作</span></div>' +
    '<div class="mdx-goals"><button type="button" data-goal="locate">寻找目标</button><button type="button" data-goal="pickup">辅助捡取</button></div>' +
    '<div aria-live="polite"><h3 data-summary></h3><ol></ol><p class="mdx-info" data-limit></p></div>' +
    '<button type="button" data-download disabled>导出预演记录 ↓</button></section></div>' +
    '<footer>支持 Studio 诊断包中解压出的 state.json。只读历史状态，示例目标与快照相互独立。未运行 YOLO 或连接实机。</footer>' +
    '</div></div>'
  const one = sel=>root.querySelector(sel)
  const all = sel=>Array.from(root.querySelectorAll(sel))
  const show = (sel,value)=>{one(sel).textContent=value}
  let status = normalize(fixture), source = 'fixture', target = 'paper', goal = 'pickup'
  let report = null, generation = 0, fileId = 0, closed = false
  for (const [id,title] of [['paper','纸团'],['bottle','水瓶'],['ball','小球']]) {
    for (const place of ['[data-boxes]', '.mdx-options']) {
      const el = document.createElement('button')
      el.type = 'button'
      el.dataset.target = id
      el.textContent = title
      el.setAttribute('aria-label',(place==='[data-boxes]'?'图中':'选择')+title)
      el.onclick=()=>{ if(target!==id) one('[data-missing]').checked=false; target=id; render() }
      one(place).appendChild(el)
    }
  }
  function metrics() {
    const {posture,estop,pct,hz,online,total,imu,notices} = status
    const rows = [['电量',pct===null?'—':Math.round(pct)+'%'],['舵机在线',(online??'—')+' / '+(total??'—')],
      ['控制频率', hz===null?'—':hz.toFixed(1)+' Hz'],['IMU',imu],['姿态',posture],['卸力状态',estop]]
    one('.mdx-metrics').replaceChildren(...rows.map(([key,value])=>{
      const el=document.createElement('div'), k=document.createElement('span'), v=document.createElement('strong')
      k.textContent=key; v.textContent=value; el.append(k,v)
      return el
    }))
    show('[data-source]',source==='fixture'?'Studio 12.9 测试快照 · 非实机':'已导入历史快照 · 非实时')
    show('[data-note]',notices.length?notices.join(' · '):'状态仅供回看，不能用于授权运动')
    one('[data-note]').classList.toggle('mdx-warn',!!notices.length)
  }
  async function render() {
    const token=++generation
    report=null
    one('[data-download]').disabled=true
    const visible=!one('[data-missing]').checked
    all('[data-target]').forEach(el=>{
      el.setAttribute('aria-pressed',String(el.dataset.target===target))
      el.hidden=!!el.closest('[data-boxes]') && !visible && el.dataset.target===target
    })
    all('[data-object]').forEach(el=>el.style.display=el.dataset.object===target&&!visible?'none':'')
    all('[data-goal]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.goal===goal)))
    one('[data-lost]').hidden=visible
    metrics()
    const input={goal,target,visible,snapshot:status.notices.length?'incomplete':source}
    one('ol').replaceChildren()
    show('[data-summary]','生成中…')
    show('[data-limit]','')
    try {
      const result=await query(input)
      if (closed||token!==generation) return
      if (result?.simulation!==true || result.executed!==false || !Array.isArray(result.steps)
          || !result.steps.every(s=>typeof s==='string') || typeof result.summary!=='string'
          || typeof result.limitation!=='string') throw Error()
      const {steps,summary,limitation}=result
      show('[data-summary]',summary)
      show('[data-limit]',limitation)
      for(const step of steps) {
        const li=document.createElement('li')
        li.textContent=step
        one('ol').appendChild(li)
      }
      report={simulation:true,executed:false,source,input,summary,steps,limitation,status}
      one('[data-download]').disabled=false
    } catch {
      if(!closed && token===generation) {
        show('[data-summary]','暂时无法生成预演')
        show('[data-limit]','请重新选择任务。没有发送设备指令。')
      }
    }
  }
  all('[data-goal]').forEach(el=>el.onclick=()=>{goal=el.dataset.goal;render()})
  one('[data-missing]').onchange=render
  one('[data-import]').onclick=()=>one('[type=file]').click()
  one('[type=file]').onchange=async e=>{
    const f=e.target.files[0]
    e.target.value=''
    if(!f) return
    const pick=++fileId
    try {
      if(f.size>2*1024*1024)throw Error()
      const next=normalize(JSON.parse(await f.text()))
      if(closed||pick!==fileId)return
      one('[data-error]').hidden=true
      status=next;source='archive';render()
    } catch {
      if(closed||pick!==fileId)return
      show('[data-error]','导入失败，仍显示原快照。请选用解压后的 Studio state.json，最大 2 MB。')
      one('[data-error]').hidden=false
    }
  }
  one('[data-reset]').onclick=()=>{
    fileId++;one('[data-error]').hidden=true
    status=normalize(fixture);source='fixture';target='paper';goal='pickup'
    one('[data-missing]').checked=false;render()
  }
  one('[data-download]').onclick=()=>{
    if(!report)return
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}))
    a.download='microduck-preview.json'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1500)
  }
  render()
  return ()=>{closed=true; root.replaceChildren()}
}

export function apply(ctx) {
  function Panel() {
    const ref=React.useRef(null)
    React.useEffect(()=>{
      const cleanup=mount(ref.current,input=>ctx.profile.services.query('microduck.preview',input))
      const detach=attachReplay(ref.current)
      return ()=>{detach(); cleanup()}
    },[])
    return React.createElement('div',{ref})
  }
  ctx.homeEntries.register({id:'microduck-3w',icon:'plugin',titleKey:'MicroDuck',order:50,placement:'secondary',component:Panel})
}

// Separate from the static preview, snapshot imports and tool inputs.
// Accept offline measurements only from the viewer which opened this panel.
function attachReplay(root){
  if(typeof window==='undefined' || window.location.origin!=='http://127.0.0.1:14177' || !window.opener)
    return ()=>{}
  const viewer=window.opener
  const strip=document.createElement('section')
  strip.className='mdx-feed'
  strip.hidden=true
  strip.innerHTML='<div><small data-medium>回放观测 · 合成视频</small><strong data-paper></strong></div>'+
    '<div><small>中心坐标</small><strong data-center></strong></div>'+
    '<div><small>规则置信度</small><strong data-score></strong></div>'+
    '<div><small data-clock>帧时间</small><strong data-at></strong></div>'+
    '<p>只读观测 · 不执行动作。下方任务预演使用独立的示意图与状态快照。</p>'
  root.querySelector('.mdx header').after(strip)
  let origin='', lastSeq=0, lastStamp=0, expires=0
  const put=(key,value)=>{strip.querySelector('[data-'+key+']').textContent=value}
  const labels={paused:'已暂停',lost:'目标丢失',ambiguous:'多个候选',searching:'连续确认中',
    visible:'纸团候选',stale:'画面过期'}
  function render(status,box,at,clock,clipMs=null){
    strip.hidden=false
    strip.dataset.state=status
    put('paper',labels[status])
    put('center',box?Math.round((box.x+box.w/2)*100)+'%, '+Math.round((box.y+box.h/2)*100)+'%':'—')
    put('score',box?Math.round(box.score*100)+'%':'—')
    put('clock',clipMs!==null?'录像进度':clock==='capture'?'采集时间':clock==='presentation'?'呈现时间':'帧时间')
    put('at',clipMs!==null?(clipMs/1000).toFixed(2)+' s':at?new Date(at).toTimeString().slice(0,8)+'.'+String(at%1000).padStart(3,'0'):'—')
  }
  function receive(e){
    if(e.source!==viewer || !/^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}$/.test(e.origin) ||
       (origin && origin!==e.origin))return
    const d=e.data
    if(!d || d.type!=='microduck.paper.v1'||!['synthetic','recording'].includes(d.source)||d.executed!==false||
       !Number.isSafeInteger(d.seq)||d.seq<=lastSeq||typeof d.status!=='string'||
       !Object.hasOwn(labels,d.status))return
    origin=e.origin
    lastSeq=d.seq
    const {box,at,status,clock,clipMs}=d
    put('medium',d.source==='recording'?'回放观测 · 本地录像':'回放观测 · 合成视频')
    const now=Date.now()
    expires=0
    if(status==='paused'||status==='stale')return render(status)
    if(!Number.isSafeInteger(at)||at<=lastStamp||at>now+25||now-at>=500||
        !['capture','presentation'].includes(clock))return render('stale')
    if(d.source==='recording'?(!Number.isSafeInteger(clipMs)||clipMs<0):clipMs!==null)return render('stale')
    lastStamp=at
    if(status==='visible'){
      if(!box || ![box.x,box.y,box.w,box.h,box.score].every(v=>Number.isFinite(v)&&v>=0&&v<=1)
         || box.w===0||box.h===0||box.x+box.w>1.000001||box.y+box.h>1.000001||box.score<.65)
        return render('stale')
    }else if(box!==null)return render('stale')
    expires=at+500
    render(status,box,at,clock,clipMs)
  }
  function expire(){
    if(expires && (Date.now()>=expires || Date.now()<lastStamp-25 || viewer.closed)){
      expires=0
      render('stale')
    }
  }
  const tick=setInterval(expire,70)
  window.addEventListener('message',receive)
  document.addEventListener('visibilitychange',expire)
  return ()=>{
    clearInterval(tick)
    document.removeEventListener('visibilitychange',expire)
    window.removeEventListener('message',receive)
    strip.remove()
  }
}
