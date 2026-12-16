// Opt-in local demonstration. The canvas is the only video source.
// Keep the background static so video compression spends its budget on the ball.
(() => {
  function workshop() {
    const scene=document.createElement('canvas');
    scene.width=640; scene.height=360;
    const c=scene.getContext('2d');
    const rect=(x,y,w,h,r,color)=>{
      c.fillStyle=color; c.beginPath(); c.roundRect(x,y,w,h,r); c.fill();
    };
    const point=(x,y,r,color)=>{
      c.fillStyle=color; c.beginPath(); c.arc(x,y,r,0,Math.PI*2); c.fill();
    };
    const line=(x,y,u,v,color,w=1)=>{
      c.strokeStyle=color; c.lineWidth=w;
      c.beginPath(); c.moveTo(x,y); c.lineTo(u,v); c.stroke();
    };
    const shade=(top,bottom,a,b)=>{
      const gradient=c.createLinearGradient(0,top,0,bottom);
      gradient.addColorStop(0,a); gradient.addColorStop(1,b);
      return gradient;
    };
    rect(0,0,640,121,0,shade(0,121,'#c1d9d0','#98bdb4'));
    rect(0,110,640,11,0,'#6c9992');
    rect(0,121,640,239,0,shade(121,360,'#d3e0d9','#f7f5e9'));
    // The tile rows are uniformly spaced on the ground before projection.
    for(let i=-12;i<=12;i++)
      line(320+i*32,121,320+i*94,360,'#aec6bf',1);
    for(let i=0;i<8;i++){
      const y=121+124*i/(10-i);
      line(0,y,640,y,'#aec6bf',1);
    }
    rect(0,121,640,40,0,shade(121,161,'#183e3930','#183e3900'));
    // Workbench and rolling cabinet.
    c.fillStyle='#1e423a21';
    c.beginPath(); c.ellipse(350,137,284,12,0,0,Math.PI*2); c.fill();
    for(const x of [75,542]) rect(x,82,12,55,3,'#37635e');
    rect(78,81,469,15,2,'#5c877e');
    rect(396,87,126,49,4,'#527a73');
    for(let i=0;i<3;i++){
      rect(400,90+i*15,118,13,2,'#769d91');
      rect(444,93+i*15,30,3,1,'#385954');
    }
    rect(56,73,518,14,4,'#ba865d');
    rect(56,72,518,8,4,'#efc68e');
    // Lab display with a miniature signal trace.
    rect(303,56,10,16,2,'#3e625d');
    rect(283,69,50,4,2,'#3e625d');
    rect(252,15,112,48,6,'#315953');
    rect(257,20,102,38,3,'#143d3a');
    for(let i=1;i<8;i++)line(257+13*i,20,257+13*i,58,'#29514e');
    line(257,39,359,39,'#29514e');
    for(let i=1;i<96;i++){
      const wave=x=>39+8*Math.sin(x/7)+4*Math.sin(x/3);
      line(259+i,wave(i-1),260+i,wave(i),'#b4eeb1',1.8);
    }
    // Tilted books and tool jars.
    for(const [x,h,tint] of [[152,23,'#55878b'],[165,30,'#fff1c6'],[178,18,'#436b67']]){
      rect(x,72-h,11,h,1,tint); rect(x+2,76-h,7,3,1,'#e8debb');
    }
    line(218,70,210,41,'#b68e50',4);
    line(221,70,229,43,'#4d736c',4);
    rect(207,52,26,20,4,'#e0ece5');
    rect(398,51,45,21,3,'#648e88');
    rect(403,56,15,6,1,'#bfeddc');
    point(432,62,6,'#284e4c');
    point(432,62,2,'#d6d7bb');
    // Plant at the left edge of the bench.
    for(const [x,y,angle] of [[79,34,-.88],[111,39,.97],[95,24,.18],[72,52,-1.3],[116,54,1.3]]){
      line(95,83,x,y,'#538370',3);
      c.fillStyle=x>95?'#659b76':'#377562';
      c.beginPath(); c.ellipse(x,y+16,9,19,angle,0,Math.PI*2); c.fill();
    }
    rect(71,83,48,42,8,'#e0c49b');
    rect(67,80,56,11,4,'#f1d6ad');
    // Articulated work light.
    line(516,70,536,34,'#39665e',5);
    line(536,34,499,23,'#39665e',5);
    point(536,34,6,'#4c8176');
    rect(495,68,39,5,2,'#35675e');
    c.save(); c.translate(496,26); c.rotate(.55);
    rect(-13,0,26,16,5,'#477e74');
    rect(-17,12,34,6,3,'#325c58');
    rect(-13,17,26,2,1,'#fff6cc');
    c.restore();
    // A fixed high-contrast mark remains visible in every frame.
    rect(16,14,161,33,9,'#163d36');
    point(33,30,5,'#cffa89');
    c.fillStyle='#f2faef';
    c.font='bold 16px "PingFang SC", "Microsoft YaHei", sans-serif';
    c.fillText('合成视频 / SIM',46,36);
    rect(460,308,164,36,9,'#163d36');
    return scene;
  }

  function ball(ctx,t) {
    // A continuous figure-eight path. Scale and contact shadow follow depth.
    const a=t*.72;
    const x=407+132*Math.sin(a), contact=250+37*Math.sin(2*a);
    const r=37+.115*(contact-250);
    ctx.save();
    ctx.translate(x,contact);
    ctx.scale(r,r);
    ctx.save();
    ctx.scale(1,.19);
    const shadow=ctx.createRadialGradient(.15,0,0,.15,0,1.28);
    shadow.addColorStop(0,'#33241bb0'); shadow.addColorStop(1,'#34493d00');
    ctx.fillStyle=shadow; ctx.fillRect(-1.5,-1.5,3.2,3);
    ctx.restore();
    ctx.translate(0,-1);
    ctx.beginPath(); ctx.arc(0,0,1,0,Math.PI*2);
    const skin=ctx.createRadialGradient(-.39,-.52,.03,-.16,-.23,1.23);
    skin.addColorStop(0,'#ffe499'); skin.addColorStop(.26,'#ffb236');
    skin.addColorStop(.64,'#fc7817'); skin.addColorStop(.91,'#bf400f');
    skin.addColorStop(1,'#e56822');
    ctx.fillStyle=skin; ctx.fill(); ctx.clip();
    // Orthographic projection of two small circles on a rolling sphere.
    ctx.rotate((x-320)/37);
    const turn=.72*Math.sin(2*a);
    for(const side of [-1,1]){
      ctx.beginPath();
      let visible=false;
      for(let i=0;i<=96;i++){
        const u=i*Math.PI/48, px=.866*Math.cos(u), pz=.866*Math.sin(u);
        const py=.5*side*Math.cos(turn)-pz*Math.sin(turn);
        const front=.5*side*Math.sin(turn)+pz*Math.cos(turn)>=0;
        if(front) visible?ctx.lineTo(px,py):ctx.moveTo(px,py);
        visible=front;
      }
      ctx.lineWidth=.085;ctx.strokeStyle='#ffefc9d8';ctx.stroke();
    }
    ctx.restore();
  }

  function paper(ctx,x,y,angle){
    ctx.save()
    ctx.translate(x,y)
    ctx.fillStyle='#17393140'
    ctx.beginPath();ctx.ellipse(3,31,48,10,0,0,Math.PI*2);ctx.fill()
    ctx.rotate(angle)
    function facet(color,coords){
      ctx.fillStyle=color
      ctx.beginPath()
      for(let i=0;i<coords.length;i+=2)ctx.lineTo(coords[i],coords[i+1])
      ctx.closePath();ctx.fill()
    }
    facet('#fffefb',[-39,-9,-26,-27,-9,-24,4,-34,22,-25,38,-13,34,2,42,16,19,31,-1,28,-19,34,-37,14])
    facet('#aeb9c2',[-39,-9,-22,3,-37,14,-19,34,-7,12,-22,3])
    facet('#c5cdd0',[-26,-27,-9,-24,5,0,-12,-17])
    facet('#b3bec7',[-20,4,6,-6,17,-20,8,-2])
    facet('#a7b6c1',[4,-34,18,-21,38,-13,14,-18])
    facet('#b6c1cd',[34,2,12,14,6,-2,7,18])
    facet('#93a4ab',[42,16,19,31,-1,28,22,24])
    facet('#bdc9cc',[-19,34,-1,28,7,18,-13,25])
    facet('#9dabb3',[-23,3,-2,7,8,20,-4,11])
    ctx.restore()
  }
  let current = null;
  window.producerStatus = () => current?.status() ?? null;
  window.stopProducer = () => current?.close();
  window.startProducer = async (url) => {
    const origin='127.0.0.1:'+location.port;
    if (location.protocol!=='http:' || location.host!==origin || !location.port ||
        url!=='ws://'+origin+'/demo-source') throw Error('Expected same-origin demo socket');
    current?.close();
    const scene=workshop();
    const canvas=document.createElement('canvas');
    canvas.width=640; canvas.height=360;
    const ctx=canvas.getContext('2d',{alpha:false});
    let frames=0, active=false, closed=false, direction=null;
    const started=performance.now();
    function draw() {
      frames++;
      ctx.drawImage(scene,0,0);
      const t=(performance.now()-started)/1000
      ball(ctx,t)
      const sceneMode=document.getElementById('scene')?.value
      if(sceneMode!=='hidden')paper(ctx,136+42*Math.sin(.7*t),224+12*Math.cos(t),.15*Math.cos(t))
      if(sceneMode==='pair')paper(ctx,309,316,-.35)
      ctx.fillStyle='#e0f6c9';
      ctx.font='bold 17px ui-monospace, monospace';
      ctx.fillText('FRAME '+String(frames).padStart(6,'0'),478,332);
    }
    draw();
    const stream=canvas.captureStream(24);
    const timer=setInterval(draw,1000/24);
    const pc=new RTCPeerConnection({iceServers:[]});
    pc.addTransceiver(stream.getVideoTracks()[0],{direction:'sendonly',streams:[stream]});
    const audio=pc.addTransceiver('audio',{direction:'sendonly'});
    const channel=pc.createDataChannel('test');
    const ws=new WebSocket(url);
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
        channel.send(JSON.stringify({jsonrpc:'2.0',id:req.id,result:{width:640,height:360,rotate:0}}));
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
