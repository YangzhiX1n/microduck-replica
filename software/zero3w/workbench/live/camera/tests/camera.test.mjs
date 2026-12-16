import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createCamera} from '../index.js';

const real = {source:'camera',power:'on',service_state:'online'};
const producer = {id:'a',meta:{release:'fixture',api_version:73,serial:'private'}};
const next=()=>new Promise(resolve=>setImmediate(resolve));

function fixture({rvfc=true}={}) {
  const states=[], timers=new Map(), callbacks=new Map(), sockets=[], peers=[];
  let n=0, time=0;
  const video = {
    paused:true, parentElement:{clientWidth:400,clientHeight:300}, style:{},
    videoWidth:320, videoHeight:240, total:0, drops:0,
    getVideoPlaybackQuality(){return {totalVideoFrames:this.total,droppedVideoFrames:this.drops}},
    play(){this.paused=false}, pause(){this.paused=true},
    addEventListener(type,fn){this[type]=fn},removeEventListener(type){this[type]=null},
  };
  if (rvfc) {
    video.requestVideoFrameCallback=fn=>{callbacks.set(++n,fn);return n};
    video.cancelVideoFrameCallback=id=>callbacks.delete(id);
  }
  class Socket {
    constructor(url){this.url=url;this.readyState=1;this.sent=[];sockets.push(this)}
    send(raw){this.sent.push(JSON.parse(raw))}
    receive(msg){this.onmessage?.({data:JSON.stringify(msg)})}
    close(){this.readyState=3}
  }
  class Peer {
    constructor(config){assert.deepEqual(config,{iceServers:[]});peers.push(this)}
    async setRemoteDescription(offer){this.remoteDescription=offer}
    async createAnswer(){return {type:'answer',sdp:'local-sdp'}}
    async setLocalDescription(answer){this.localDescription=answer}
    async addIceCandidate(ice){this.ice=ice}
    close(){this.closed=true}
  }
  const cam=createCamera({video, WebSocket:Socket, RTCPeerConnection:Peer,
    now:()=>time, location:{protocol:'http:',host:'127.0.0.1:1111'},
    setTimeout:(fn,ms)=>{assert.equal(ms,1000); timers.set(++n,fn); return n},
    clearTimeout:id=>timers.delete(id), onState:s=>states.push(s)});
  function advance(seconds) {
    for(let i=0;i<seconds;i++){
      time+=1000;
      for(const [id,fn] of [...timers]) {timers.delete(id);fn()}
    }
  }
  function frame() {
    for(const [id,fn] of [...callbacks]) {callbacks.delete(id);fn()}
  }
  async function connect(sources=[producer]) {
    cam.start(real);
    const ws=sockets.at(-1);
    ws.onopen();
    ws.receive({type:'welcome'});
    ws.receive({type:'list', producers:sources});
    await next();
    if (ws.readyState===1) {
      ws.receive({type:'sessionStarted',sessionId:'s'});
      await next();
    }
    return {ws, pc:peers.at(-1)};
  }
  async function receive() {
    const {ws,pc}=await connect();
    const track={kind:'video',stop(){this.stopped=true}};
    pc.ontrack({track,streams:[{getTracks:()=>[track]}]});
    return {ws,pc,track};
  }
  return {cam,video,advance,frame,connect,receive,sockets,peers,timers,callbacks,states,last:()=>states.at(-1)};
}

test('camera-link.js is identical to the Studio 2026.12.9 release',()=>{
  const src=readFileSync(new URL('../camera-link.js',import.meta.url));
  assert.equal(createHash('sha256').update(src).digest('hex'),'ba9652e0b000f01233abc0c76638cddc5092625af1b6e71db15ab20ff74c0789');
});
test('only powered online camera configuration opens the fixed proxy',async()=>{
  const f=fixture();
  for(const info of [null,{}, {...real,power:'off'},{...real,power:'absent'},{...real,source:'test'},
    {...real,source:'unknown'},{...real,service_state:'offline'},{...real,service_state:'unknown'}]){
    f.cam.start(info);
    assert.equal(f.last().state,'error');
  }
  assert.equal(f.sockets.length,0);
  assert.throws(()=>createCamera({video:f.video,path:'//elsewhere'}));
  const {ws}=await f.connect();
  assert.equal(ws.url,'ws://127.0.0.1:1111/media-ws');
  assert.equal(f.last().verified,false);
  assert.ok(!JSON.stringify(f.last()).includes('private'));
  f.cam.dispose();
});
test('rejects simulated, test, absent or ambiguous producers before session start',async()=>{
  const f=fixture();
  const source=flags=>[{...producer,meta:{...producer.meta,...flags}}];
  for(const producers of [source({simulated:true}),source({simulated:'true'}),source({source:'test'}),
    [],[producer,{...producer,id:'b'}]]) {
    const {ws}=await f.connect(producers);
    assert.equal(f.last().state,'error');
    assert.equal(ws.readyState,3);
    assert.deepEqual(ws.sent,[{type:'list'}]);
    assert.equal(f.timers.size,0);
  }
  assert.equal(f.peers.length,0);
});
test('answers only in-session signaling and requests only media.video once',async()=>{
  const f=fixture();
  const {ws,pc}=await f.connect();
  ws.receive({type:'peer',sessionId:'old',sdp:{type:'offer',sdp:'replay'}});
  ws.receive({type:'peer',sessionId:'s',ice:{candidate:'ice',sdpMLineIndex:0}});
  ws.receive({type:'peer',sessionId:'s',sdp:{type:'offer',sdp:'current'}});
  await next();
  assert.equal(pc.ice.candidate,'ice');
  assert.equal(pc.remoteDescription.sdp,'current');
  const out=[];
  const channel={readyState:'open',send:raw=>out.push(JSON.parse(raw)),close(){this.closed=true}};
  pc.ondatachannel({channel});
  channel.onopen();
  assert.equal(out.length,1);
  assert.equal(out[0].method,'media.video');
  assert.deepEqual(out[0].params,{});
  const notify=msg=>channel.onmessage({data:JSON.stringify(msg)});
  notify({method:'robot.move',params:{width:100,height:100}});
  notify({id:out[0].id,result:{width:100,height:100,rotate:45}});
  assert.equal(f.last().metadata,null);
  notify({method:'media.video',params:{width:320,height:240,rotate:90}});
  assert.equal(f.last().metadata.rotate,90);
  assert.deepEqual([f.video.style.width,f.video.style.height],['300px','400px']);
  assert.equal(f.last().state,'negotiating');
  f.cam.stop();
  assert.equal(out.length,1);
  assert.ok(channel.closed);
  assert.deepEqual(ws.sent.map(m=>m.type),['list','startSession','peer','endSession']);
});
test('no playback on socket, track, or clock alone; real frames expire after 10 s',async()=>{
  const f=fixture();
  const {track,ws,pc}=await f.receive();
  assert.ok(f.video.muted && f.video.playsInline);
  f.video.currentTime=99;
  f.video.playing();
  f.advance(3);
  assert.equal(f.last().state,'receiving');
  f.frame();
  assert.equal(f.last().state,'playing');
  f.advance(9);
  assert.equal(f.last().state,'playing');
  f.video.currentTime=115;
  f.advance(1);
  assert.equal(f.last().state,'error');
  assert.match(f.last().error,/超时/);
  assert.ok(track.stopped && pc.closed && ws.readyState===3);
  assert.equal(f.video.srcObject,null);
  assert.equal(f.callbacks.size+f.timers.size,0);
});
test('fallback counts only non-dropped frames and times out on all drops',async()=>{
  const f=fixture({rvfc:false});
  await f.receive();
  f.video.total=4; f.video.drops=4;
  f.advance(1);
  assert.equal(f.last().state,'receiving');
  f.video.total=5;
  f.advance(1);
  assert.equal(f.last().frames,1);
  f.video.total+=15; f.video.drops+=15;
  f.advance(10);
  assert.equal(f.last().state,'error');
});
test('signaling disconnection, peer failure, track end and first-frame timeout clear playback',async()=>{
  for(const reason of ['signal','peer','track','timeout']){
    const f=fixture(), {ws,pc,track}=await f.receive();
    if(reason==='signal')ws.onclose();
    if(reason==='peer'){pc.connectionState='disconnected';pc.onconnectionstatechange()}
    if(reason==='track')track.onended();
    if(reason==='timeout')f.advance(11);
    assert.equal(f.last().state,'error');
    assert.equal(f.video.srcObject,null);
    assert.ok(pc.closed && track.stopped && ws.readyState===3);
    assert.equal(f.timers.size+f.callbacks.size,0);
  }
});
test('restart cannot replay a previous session frame; disposed connections cannot reopen',async()=>{
  const f=fixture(), old=await f.receive();
  const late=[...f.callbacks.values()][0];
  const newer=await f.receive();
  late();
  assert.equal(f.last().state,'receiving');
  assert.ok(old.pc.closed && old.track.stopped);
  f.cam.dispose();
  assert.equal(f.timers.size+f.callbacks.size,0);
  assert.ok(newer.track.stopped && newer.pc.closed);
  f.cam.start(real);
  assert.equal(f.sockets.length,2);
});
