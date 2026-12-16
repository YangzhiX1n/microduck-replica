import {locateOrange} from './tracker.mjs'
import {paperRegions,paperSequence,TTL} from './paper.mjs'

// Measure upright pixels after decoding. No access to the synthetic scene controls.
export function createVision(video,button,box,caption,paperButton,publish,fresh){
  const canvas=document.createElement('canvas')
  const ctx=canvas.getContext('2d',{willReadFrequently:true})
  let mode=null, rotation=null, request=null, timer=null, last=0, lastSample=0
  let sequence=paperSequence()
  const screen=video.parentElement
  function clear(message){
    box.hidden=true
    caption.textContent=message
  }
  function revoke(status){
    sequence.invalid(status)
    publish({status,box:null,at:null,clock:null})
  }
  function stop(reason='本地分析 · 仅标记候选'){
    mode=null
    button.textContent='定位橙球'
    paperButton.textContent='识别纸团'
    for(const b of [button,paperButton])b.setAttribute('aria-pressed','false')
    if(request!==null)video.cancelVideoFrameCallback(request)
    request=null
    clearInterval(timer)
    if(canvas.width)canvas.width=0
    clear(reason)
    revoke('paused')
  }
  function expire(){
    clear('画面过期 · 已撤框')
    revoke('stale')
  }
  function tick(now,meta){
    if(!mode)return
    request=video.requestVideoFrameCallback(tick)
    if(now-lastSample<90)return
    lastSample=now
    const w=video.videoWidth,h=video.videoHeight
    const captured=Number.isFinite(meta.captureTime)
    const stamp=captured?meta.captureTime:meta.presentationTime
    if(!fresh()||!w||!h||video.paused||rotation===null||!Number.isFinite(stamp)||
       now-stamp>=TTL||stamp>now+25)return expire()
    const side=rotation===90||rotation===270
    const scale=Math.min(1,320/Math.max(w,h))
    const cw=Math.round(scale*(side?h:w)),ch=Math.round(scale*(side?w:h))
    try{
      if(canvas.width!==cw || canvas.height!==ch){
        canvas.width=cw
        canvas.height=ch
      }
      ctx.setTransform(1,0,0,1,cw/2,ch/2)
      ctx.rotate(rotation*Math.PI/180)
      ctx.drawImage(video,-w*scale/2,-h*scale/2,w*scale,h*scale)
      const pixels=ctx.getImageData(0,0,cw,ch)
      last=stamp
      let mark
      if(mode==='paper'){
        const result=sequence.next(paperRegions(pixels),stamp,performance.now())
        publish({...result,at:Math.round(performance.timeOrigin+stamp),clock:captured?'capture':'presentation'})
        mark=result.box
        if(!mark)return clear({lost:'纸团丢失 · 已撤框',ambiguous:'多个候选 · 暂停选择',
          searching:'正在确认连续画面',stale:'画面过期 · 已撤框'}[result.status])
      }else{
        mark=locateOrange(pixels)
        if(!mark)return clear('没有唯一的橙球候选')
      }
      const fit=Math.min(screen.clientWidth/cw,screen.clientHeight/ch)
      const dw=cw*fit,dh=ch*fit
      box.style.left=((screen.clientWidth-dw)/2+mark.x*dw)+'px'
      box.style.top=((screen.clientHeight-dh)/2+mark.y*dh)+'px'
      box.style.width=mark.w*dw+'px'
      box.style.height=mark.h*dh+'px'
      box.hidden=false
      const x=mark.x+mark.w/2
      caption.textContent=(mode==='paper'?'纸团候选':'橙球候选')+' · '+(x<.4?'偏左':x>.6?'偏右':'居中')
    }catch{stop('无法分析视频帧。')}
  }
  function activate(target){
    if(mode===target)return stop('已暂停定位')
    stop()
    if(!ctx||!video.requestVideoFrameCallback)return stop('当前浏览器不支持视频帧读取')
    mode=target
    sequence=paperSequence()
    const ctrl=target==='paper'?paperButton:button
    ctrl.textContent=target==='paper'?'暂停识别':'停止定位'
    ctrl.setAttribute('aria-pressed','true')
    clear('正在分析视频…')
    last=performance.now()
    request=video.requestVideoFrameCallback(tick)
    timer=setInterval(()=>{if(performance.now()-last>=TTL||!fresh())expire()},80)
  }
  button.onclick=()=>activate('ball')
  paperButton.onclick=()=>activate('paper')
  return {
    update(angle){
      if(angle!==rotation && mode)expire()
      rotation=angle
      button.disabled=paperButton.disabled=angle===null
    },
    reset(){
      rotation=null
      button.disabled=paperButton.disabled=true
      stop()
    }
  }
}
