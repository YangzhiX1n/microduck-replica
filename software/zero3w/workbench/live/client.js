import {recordingPlayer} from './recording.js'
import {createVision} from './vision.js'
import {createCamera} from './camera/index.js'

const el = id => document.getElementById(id)
const show = (id,value) => { el(id).textContent = value ?? '—' }
const setStatus = (message,state='') => { show('status',message); el('status').dataset.state=state }
const warn = message => { el('error').hidden=!message; show('error',message) }
const metric = (n,places,unit) => Number.isFinite(n) ? n.toFixed(places)+unit : '—'
const labels = {
  posture:{holding:'保持姿态',policy:'策略中',walking:'行走中',limp:'卸力姿态',homing:'回中',
    sitting:'坐姿',commissioning:'标定中',starting:'启动中',absent:'未连接'},
  estop:{ready:'可请求卸力',confirmed:'已确认卸力',pending:'卸力待确认',unavailable:'卸力不可用'},
  imu:{ok:'正常',frozen:'冻结',missing:'缺失',unverified:'方向待核'},
  phase:{control:'运动控制',ready:'就绪',moving:'移动中',holding:'保持中',read_error:'读取异常',
    power_pending:'等待上电',stop_unconfirmed:'停止待确认',configuration_error:'配置异常',
    configuring_bus:'配置总线',waiting_for_bus:'等待总线'}
}
const errors = {
  login:'登录失败，请核对 Studio 密码后重新连接。',session:'Studio 会话已失效，请重新连接。',
  protocol:'收到不支持的数据，已断开。',studio:'无法确认 Studio 接口，请检查地址与版本。',
  connection:'无法连接 Studio，请检查服务地址、网络和证书。'
}
let cfg, ws=null, sample=null, received=0, videoMode='stopped', generation=0
const age = () => sample ? Math.ceil(performance.now()-received)+sample.robotd_age_ms : Infinity
const fresh = () => ws?.readyState===1 && age()<1500
const send = op => { if(ws?.readyState===1) ws.send(JSON.stringify({op})) }
function draw(data){
  show('battery',metric(data?.battery.pct,0,'%'))
  show('volts',metric(data?.battery.volts,2,' V'))
  const motors=data?.servos
  show('servos',motors?.online!=null && motors.total!=null ? motors.online+' / '+motors.total : '—')
  show('rate',metric(data?.loop.hz,1,' Hz'))
  show('target',data?.loop.target!=null?'目标 '+data.loop.target+' Hz':'—')
  for(const key of ['imu','phase','estop','posture']){
    const code=data?.[key]?.status ?? data?.[key]?.state ?? data?.[key]
    show(key,data ? labels[key][code] ?? '未知' : '—')
  }
  show('build',data?.build)
  show('age',data ? age()+' ms 前' : '等待读数')
  el('save').disabled=el('video').disabled=!data
}
function videoStatus(state,hint){
  videoMode=state
  const playing=state==='playing'
  el('screen').classList.toggle('playing',playing)
  el('waiting').hidden=playing
  show('videoHint',hint)
  if(!playing) show('dimensions','等待视频输入')
  show('video', ['error','stopped'].includes(state) ? '打开预览' : playing ? '关闭预览' : '取消预览')
}
let panel=null, detection=null,serial=0, recording=false, running=false
const panelOrigin='http://127.0.0.1:14177'
function forward(){
  // The sole transfer is replay metadata, sent to the window opened by this page.
  if(cfg?.demo && cfg.agnes && panel && !panel.closed && detection){
    panel.postMessage(detection,panelOrigin)
  }
}
function observe(event){
  const {status,box,at,clock}=event
  detection={type:'microduck.paper.v1',source:recording?'recording':cfg?.demo?'synthetic':'studio',seq:++serial,
    clipMs:recording && at!==null ? Math.round(1000*document.querySelector('video').currentTime) : null,
    status,box,at,clock,executed:false}
  el('paperStatus').dataset.state=status
  show('paperStatus',({paused:'已暂停',visible:'纸团候选',lost:'目标丢失',stale:'画面过期',
    ambiguous:'多个候选',searching:'连续确认中'})[status])
  show('center',box?Math.round(100*(box.x+box.w/2))+'%, '+Math.round(100*(box.y+box.h/2))+'%':'—')
  show('score',box?Math.round(100*box.score)+'%':'—')
  show('clock',recording?'录像进度':clock==='capture'?'采集时间':clock==='presentation'?'呈现时间 · 无采集戳':'帧时间')
  show('stamp',detection.clipMs!==null?(detection.clipMs/1000).toFixed(2)+' s':at?new Date(at).toTimeString().slice(0,8)+'.'+String(at%1000).padStart(3,'0'):'—')
  forward()
}
const vision=createVision(document.querySelector('video'),el('track'),el('mark'),el('candidate'),
  el('paper'),observe,()=>recording?running:fresh())
const camera = createCamera({
  video:document.querySelector('video'),
  onState(s){
    if(s.state==='stopped') return
    if(s.state==='error'){
      endVideo(s.error,'error')
      return
    }
    if(!fresh()) return
    videoStatus(s.state,'正在接收视频…')
    if(s.state==='playing') vision.update(s.metadata?.rotate ?? null)
    if(s.state==='playing') show('dimensions',s.displayWidth+' × '+s.displayHeight+' · '+
      (s.metadata ? s.metadata.rotate+'°' : '方向待核')+' · '+s.frames+' 帧')
  }
})
function endVideo(hint,state='stopped'){
  ++generation
  const active=!['error','stopped'].includes(videoMode)
  vision.reset()
  camera.stop()
  window.stopProducer?.()
  if(active) send('closeVideo')
  videoStatus(state,hint)
}
function clearData(){
  sample=null
  draw(null)
  endVideo('连接状态后可打开预览')
}
function stale(reason='读数已过期'){
  clearData()
  setStatus(reason,'stale')
  show('age','暂停显示')
}
function receive(data){
  if(data.posture==='servo_session') return stale('调舵机会话中')
  if(!data.present || !data.robotd_ok || !Number.isInteger(data.robotd_age_ms) ||
      data.robotd_age_ms<0 || data.robotd_age_ms>=1500) return stale('状态不可用')
  if(!sample) videoStatus('stopped',cfg.demo?'点击「打开预览」播放合成视频':'点击「打开预览」接收画面')
  sample=data
  received=performance.now()
  setStatus(cfg.demo?'回放中':'正在接收','fresh')
  draw(data)
}
setInterval(()=>{
  if(!sample) return
  if(!fresh()) return stale()
  show('age',age()+' ms 前')
},150)
el('video').onclick=async ()=>{
  if(!fresh()) return stale()
  if(!['error','stopped'].includes(videoMode)) return endVideo('预览已关闭')
  const id=++generation
  videoStatus('request','正在检查视频来源…')
  try{
    if(cfg.demo){
      await import('./demo/producer.js')
      if(id!==generation) return
      await window.startProducer('ws://'+location.host+'/demo-source')
    }
    if(id===generation && fresh()) send('camera')
  }catch{
    if(id===generation) endVideo('无法启动合成视频。','error')
  }
}
el('save').onclick=()=>{
  if(!fresh()) return stale()
  const snapshot={...sample,robotd_age_ms:age(),simulation:cfg.demo,captured_at:new Date().toISOString(),suite_version:el('version').textContent}
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(snapshot,null,2)],{type:'application/json'}))
  a.download='state.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
const video=document.querySelector('video')
const playback=recordingPlayer({
  video,select:el('clip'),load:el('load'),close:el('unload'),pause:el('pause'),seek:el('seek'),
  onOpen(){
    recording=true
    warn('')
    el('connect').hidden=el('video').hidden=el('replayControls').hidden=true
    show('mode','录像回放')
    show('device','本机文件 · 无关联遥测')
    show('videoLabel','本地解码 · 静音')
    show('scope','录像留在浏览器 · 未连接实机')
    setStatus('载入中')
    videoStatus('request','正在读取录像…')
    vision.reset()
  },
  onPlay(){
    running=true
    videoStatus('playing','')
    vision.update(0)
    setStatus('播放中','fresh')
  },
  onPause(){
    running=false
    vision.reset()
    setStatus('暂停分析')
  },
  onProgress(seconds){show('dimensions','录像 '+seconds.toFixed(1)+' s')},
  onClose(reason){
    running=false
    vision.reset()
    recording=false
    el('connect').hidden=el('video').hidden=el('replayControls').hidden=false
    show('mode','离线联调')
    show('device',cfg.studio?'Studio 12.9 · 本机模拟控制器':'Studio 12.9 · 历史状态样本')
    show('videoLabel','合成画面 · WebRTC')
    show('scope','模拟数据 · 未连接实机')
    leave(reason)
  }
})
function resetLogin(){
  el('login').reset()
  el('login').hidden=true
}
function leave(message){
  el('load').disabled=false
  clearData()
  resetLogin()
  ws?.close()
  ws=null
  setStatus('未连接')
  show('version','—')
  show('connect',cfg.demo?'启动回放':'连接 Studio')
  warn(message)
}
function open(){
  if(recording)return
  el('load').disabled=true
  warn('')
  const socket=ws=new WebSocket('ws://'+location.host+'/telemetry')
  show('connect','断开')
  setStatus('连接中…')
  socket.onmessage=event=>{
    if(ws!==socket) return
    const msg=JSON.parse(event.data)
    if(msg.t==='login'){
      setStatus('等待登录')
      el('login').hidden=false
      const unsafe=!msg.encrypted && !msg.loopback
      el('login').classList.toggle('warn',unsafe)
      show('notice',unsafe?'此地址使用明文 HTTP，密码将通过局域网传输。仅在可信网络继续，建议改用 HTTPS。':'仅用于本次 Studio 登录。断开连接后会尝试退出会话。')
      el('password').focus()
    }else if(msg.t==='connected'){
      resetLogin()
      setStatus('等待读数')
      show('version',msg.version)
    }else if(msg.t==='state') receive(msg)
    else if(msg.t==='camera' && videoMode==='request' && fresh()) camera.start(msg.data)
    else if(msg.t==='error') leave(errors[msg.code] ?? '连接中断。')
  }
  socket.onclose=event=>{
    if(ws===socket) leave(event.code===4409?'已有页面连接，请先断开另一个窗口。':'连接已断开，请手动重新连接。')
  }
}
el('login').onsubmit=event=>{
  event.preventDefault()
  if(ws?.readyState===1) ws.send(JSON.stringify({password:el('password').value}))
  resetLogin()
  setStatus('登录中…')
}
el('connect').onclick=()=>ws ? leave() : open()
addEventListener('pagehide',()=>{playback.close();if(ws) leave()})
try{
  cfg=await (await fetch('/config.json',{cache:'no-store'})).json()
  el('agnes').hidden=!cfg.agnes
  el('replayControls').hidden=el('load').hidden=!cfg.demo
  if(cfg.agnes && cfg.demo){
    show('share','点右上角 Agnes 同步纸团观测。仅共享回放检测结果，不发送画面和动作。')
    el('agnes').onclick=e=>{
      e.preventDefault()
      if(!panel || panel.closed)panel=window.open(panelOrigin+'/', '_blank','popup,width=1080,height=860')
      if(panel)panel.focus()
      else warn('请允许此本地页面打开 Agnes 窗口。')
    }
    setInterval(forward,350)
  }
  show('device',cfg.demo ? (cfg.studio?'Studio 12.9 · 本机模拟控制器':'Studio 12.9 · 历史状态样本') : cfg.studio)
  show('mode',cfg.demo?'离线联调':'只读连接')
  el('mode').classList.toggle('demo',cfg.demo)
  if(cfg.demo){
    show('videoLabel','合成画面 · WebRTC')
    show('scope','模拟数据 · 未连接实机')
  }
  leave()
  el('connect').disabled=false
}catch{warn('无法读取工作台配置，请重新启动本机服务。')}
