// Real browser WebRTC, synthetic canvas only. The signaling endpoint stays in memory.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

async function run() {
  const browser = await chromium.launch({
    headless:true,chromiumSandbox:true,
    args:['--disable-background-networking']
  });
  try {
    const page = await browser.newPage();
    const unexpected=[];
    const url='http://127.0.0.1:15347';
    page.on('pageerror',error=>unexpected.push(String(error)));
    await page.route('**/*',r=>{
      const href=r.request().url();
      if(href===url+'/') return r.fulfill({contentType:'text/html',body:
        '<div id="screen" style="position:relative;overflow:hidden;width:240px;height:320px"><video></video></div>'});
      for(const name of ['index.js','camera-link.js']) if(href===url+'/camera/'+name)
        return r.fulfill({contentType:'text/javascript',body:fs.readFileSync(path.join(__dirname,'..',name))});
      unexpected.push(href);
      return r.abort();
    });
    await page.goto(url);
    await page.addScriptTag({path:path.join(__dirname,'producer.js')});
    const observed = await page.evaluate(async()=>{
      const {createCamera} = await import('/camera/index.js');
      const screen=document.querySelector('#screen');
      const video=screen.querySelector('video');
      const states=[], sockets=[], pending=[];
      class LocalSignaling {
        constructor(url){
          this.id=sockets.length;
          if(url!=='ws://'+location.host+(this.id?'/media-ws':'/producer')) throw Error('unexpected destination');
          this.readyState=1;
          sockets.push(this);
          queueMicrotask(()=>{
            this.onopen?.();
            if(this.id===1)for(const data of pending.splice(0))this.onmessage?.({data});
          });
        }
        send(data){
          const peer=sockets[1-this.id];
          if(!peer)pending.push(data);
          else queueMicrotask(()=>peer.onmessage?.({data}));
        }
        close(){this.readyState=3}
      }
      const original=window.WebSocket;
      window.WebSocket=LocalSignaling;
      try {await window.startProducer('ws://'+location.host+'/producer')}
      finally {window.WebSocket=original}
      const camera=createCamera({video,WebSocket:LocalSignaling,onState:s=>states.push(s)});
      const until=async fn=>{
        const end=performance.now()+13000;
        while(!fn()){
          const {errors,signals}=window.producerStatus();
          if(errors.length || states.at(-1)?.error || performance.now()>end)throw Error(JSON.stringify({errors,states,signals}));
          await new Promise(r=>setTimeout(r,40));
        }
      };
      try {
        camera.start({source:'camera',service_state:'online',power:'on'});
        await until(()=>states.at(-1)?.frames>=3 && states.at(-1)?.metadata?.rotate===90);
        const state=states.at(-1);
        const rect=video.getBoundingClientRect();
        const track=video.srcObject.getVideoTracks()[0];
        screen.style.width='120px'; screen.style.height='160px';
        await until(()=>Math.abs(video.getBoundingClientRect().width-120)<1);
        const resized=video.getBoundingClientRect();
        camera.stop();
        await until(()=>window.producerStatus().closed);
        const {methods,signals,errors,audioState}=window.producerStatus();
        return {state,signals,methods,errors,audioState,track:track.readyState,closed:sockets.every(s=>s.readyState===3),
          geometry:[rect.width,rect.height,resized.width,resized.height],srcCleared:video.srcObject===null,stopped:states.at(-1)?.state};
      } finally {
        camera.dispose();
        window.stopProducer();
      }
    });
    assert.deepEqual(unexpected,[]);
    assert.equal(observed.state.state,'playing');
    assert.deepEqual([observed.state.width,observed.state.height],[320,240]);
    assert.deepEqual([observed.state.displayWidth,observed.state.displayHeight],[240,320]);
    assert.equal(observed.state.verified,false);
    assert.ok(observed.state.frames>=3);
    assert.deepEqual(observed.geometry,[240,320,120,160]);
    assert.deepEqual(observed.errors,[]);
    assert.deepEqual(observed.methods,['media.video']);
    assert.deepEqual(observed.signals.filter(t=>t!=='peer'),['list','startSession','endSession']);
    assert.equal(observed.audioState,'inactive');
    assert.equal(observed.srcCleared,true);
    assert.equal(observed.track,'ended');
    assert.equal(observed.closed,true);
    assert.equal(observed.stopped,'stopped');
    console.log('PASS Chrome '+browser.version()+' synthetic canvas over two real WebRTC peers, '+observed.state.frames+' presented frames');
    console.log('PASS 320x240 raw frames, 90 deg clockwise display, 240x320 and 120x160 after resize');
    console.log('PASS in-memory signaling, media.video only, audio inactive, stop closes track and signaling');
  } finally {await browser.close()}
}
run().catch(error=>{console.error(error);process.exitCode=1});
