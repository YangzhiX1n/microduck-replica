// Local file branch. It never connects to Studio or merges telemetry with a file.
export function recordingPlayer({video,select,load,close,pause,seek,onOpen,onPlay,onPause,onClose,onProgress}){
  let url=null
  function finish(reason){
    if(!url)return
    const prior=url
    url=null
    video.pause()
    video.removeAttribute('src')
    video.load()
    URL.revokeObjectURL(prior)
    close.hidden=pause.hidden=seek.hidden=true
    load.hidden=false
    onClose(reason)
  }
  function time(){
    if(!url)return
    const duration=video.duration
    seek.disabled=!Number.isFinite(duration)||duration<=0
    if(!seek.disabled)seek.value=String(1000*video.currentTime/duration)
    onProgress(video.currentTime)
  }
  function playing(){
    if(!url||video.paused||video.seeking||!video.videoWidth)return
    pause.textContent='暂停录像'
    onPlay()
  }
  function freeze(){
    if(!url)return
    pause.textContent=video.ended?'重新播放':video.paused?'继续播放':'暂停录像'
    onPause()
  }
  async function play(){
    const prior=url
    try{await video.play()}
    catch(e){
      if(url===prior && e.name!=='AbortError')finish('无法播放该录像，请选用浏览器可解码的 MP4 或 WebM。')
    }
  }
  load.onclick=()=>select.click()
  select.onchange=()=>{
    const file=select.files[0]
    select.value=''
    if(!file||url||load.disabled||load.hidden)return
    url=URL.createObjectURL(file)
    load.hidden=true
    close.hidden=pause.hidden=seek.hidden=false
    seek.disabled=true
    seek.value='0'
    onOpen()
    video.src=url
    play()
  }
  close.onclick=()=>finish()
  pause.onclick=()=>video.paused?play():video.pause()
  seek.oninput=()=>{
    if(!Number.isFinite(video.duration))return
    freeze()
    video.currentTime=Number(seek.value)/1000*video.duration
  }
  for(const event of ['pause','ended','seeking','waiting'])video.addEventListener(event,freeze)
  for(const event of ['playing','seeked'])video.addEventListener(event,playing)
  video.addEventListener('timeupdate',time)
  video.addEventListener('error',()=>{if(url && video.error)finish('录像解码失败，请重新选择。')})
  return {close:()=>finish()}
}
