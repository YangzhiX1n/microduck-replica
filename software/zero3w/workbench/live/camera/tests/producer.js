// Test-only mediad peer. Signaling goes to the test runner on loopback.
// Requests neither camera nor microphone permission; pixels come from a canvas.
(() => {
  let current = null;
  window.producerStatus = () => current?.status() ?? null;
  window.stopProducer = () => current?.close();
  window.startProducer = async (url) => {
    const where = new URL(url);
    if (where.protocol !== 'ws:' || where.hostname !== '127.0.0.1' ||
        !where.port || where.username || where.password || where.hash)
      throw Error('A loopback test WebSocket URL is required');
    current?.close();
    const canvas=document.createElement('canvas');
    canvas.width=320; canvas.height=240;
    const ctx=canvas.getContext('2d');
    let frames=0, active=false, closed=false, direction=null;
    function draw() {
      ctx.fillStyle=frames++%2?'#208060':'#dbae3c';
      ctx.fillRect(0,0,320,240);
      ctx.fillStyle='white';
      ctx.fillText('SYNTHETIC / '+frames,25,55);
    }
    draw();
    const timer=setInterval(draw,80);
    const stream=canvas.captureStream(12);
    const pc=new RTCPeerConnection({iceServers:[]});
    pc.addTransceiver(stream.getVideoTracks()[0],{direction:'sendonly',streams:[stream]});
    const audio=pc.addTransceiver('audio',{direction:'sendonly'});
    const channel=pc.createDataChannel('test');
    const ws=new WebSocket(where.href);
    const methods=[], signals=[], errors=[], ice=[];
    const sessionId='synthetic', producerId='canvas';
    const send=msg=>{if(!closed && ws.readyState===1)ws.send(JSON.stringify(msg))};
    const status=()=>({methods,signals,errors,active,closed,frames,audioState:direction ?? audio.currentDirection});
    const close=()=>{
      if(closed)return status();
      active=false;
      closed=true;
      direction=audio.currentDirection;
      clearInterval(timer);
      stream.getTracks().forEach(track=>track.stop());
      channel.close(); pc.close(); ws.close();
      return status();
    };
    current={close,status};
    channel.onmessage=event=>{
      const req=JSON.parse(event.data);
      methods.push(req.method);
      if(req.method==='media.video' && JSON.stringify(req.params)==='{}'){
        channel.send(JSON.stringify({jsonrpc:'2.0',id:req.id,result:{width:320,height:240,rotate:90}}));
      } else errors.push('unexpected data channel message');
    };
    pc.onicecandidate=ev=>{
      const c=ev.candidate;
      if(c)send({type:'peer',sessionId,ice:{candidate:c.candidate,sdpMLineIndex:c.sdpMLineIndex}});
    };
    async function consume(msg){
      signals.push(msg.type);
      if(msg.type==='list') return send({type:'list',producers:[{id:producerId,meta:{kind:'microduck',api_version:'73',release:'synthetic-canvas'}}]});
      if(msg.type==='startSession' && msg.peerId===producerId && !active){
        active=true;
        send({type:'sessionStarted',sessionId});
        const offer=await pc.createOffer();
        await pc.setLocalDescription(offer);
        return send({type:'peer',sessionId,sdp:{type:'offer',sdp:offer.sdp}});
      }
      if(msg.sessionId!==sessionId || !active)throw Error('bad session');
      if(msg.type==='peer' && msg.ice){
        if(pc.remoteDescription)await pc.addIceCandidate(msg.ice);
        else ice.push(msg.ice);
      } else if(msg.type==='peer' && msg.sdp?.type==='answer'){
        await pc.setRemoteDescription(msg.sdp);
        for(const c of ice.splice(0))await pc.addIceCandidate(c);
      } else if(msg.type==='endSession')close();
      else throw Error('unexpected signaling');
    }
    let chain=Promise.resolve();
    ws.onmessage=event=>{
      chain=chain.then(()=>{if(!closed)return consume(JSON.parse(event.data))})
        .catch(e=>{if(!closed){errors.push(e.message);close()}});
    };
    return await new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>{reject(Error('producer connection timeout'));close()},5000);
      ws.onopen=()=>{
        clearTimeout(timeout);
        send({type:'welcome',peerId:'consumer'});
        resolve(status());
      };
      ws.onerror=()=>{if(!closed)errors.push('producer socket error')};
      ws.onclose=()=>{clearTimeout(timeout);close();reject(Error('producer socket closed before welcome'))};
    });
  };
})();
