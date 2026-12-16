// Upright, downsampled RGBA. A pale crumpled-paper candidate is a hypothesis,
// never proof that an object is trash. All thresholds are for the offline test.
export function paperRegions(image) {
  const {width:w,height:h,data:p}=image||{}
  if(!Number.isInteger(w)||!Number.isInteger(h)||w<16||h<16||w>320||h>320||p?.length!==w*h*4) return []
  const white=new Uint8Array(w*h), light=new Uint8Array(w*h)
  for(let i=0;i<white.length;i++){
    const r=p[4*i],g=p[4*i+1],b=p[4*i+2]
    light[i]=(r+2*g+b)>>2
    // Seed with highlights. The darker folds are measured inside the region.
    if(p[4*i+3]>=240 && light[i]>=246 && Math.max(r,g,b)-Math.min(r,g,b)<=18) white[i]=1
  }
  const stride=w+2, mask=new Uint8Array(stride*(h+2))
  for(let i=0;i<white.length;i++){
    if(!white[i])continue
    const x=i%w+1, y=Math.floor(i/w)+1
    for(let j=y-1;j<=y+1;j++)mask.fill(1,j*stride+x-1,j*stride+x+2)
  }
  for(let y=0;y<=h+1;y++)mask[y*stride]=mask[y*stride+w+1]=0
  mask.fill(0,0,stride);mask.fill(0,stride*(h+1))
  const stack=new Int32Array(mask.length),out=[],steps=[1,-1,stride,-stride]
  for(let start=stride;start<mask.length-stride;start++){
    if(!mask[start])continue
    let n=1,x0=w,x1=0,y0=h,y1=0,area=0
    mask[start]=0
    stack[0]=start
    while(n){
      const a=stack[--n],x=a%stride-1,y=Math.floor(a/stride)-1
      if(white[y*w+x]){
        x0=Math.min(x,x0);x1=Math.max(x,x1);y0=Math.min(y,y0);y1=Math.max(y,y1);area++
      }
      for(const step of steps)if(mask[a+step]){
        mask[a+step]=0;stack[n++]=a+step
      }
    }
    const bw=x1-x0+1,bh=y1-y0+1, size=bw*bh
    const aspect=Math.min(bw,bh)/Math.max(bw,bh),fill=area/size
    if(x0<2||x1>=w-2||y0<2||y1>=h-2||Math.min(bw,bh)<12||
       size>w*h*.18||aspect<.55||fill<.22||fill>.84) continue
    let neutralFolds=0,edges=0
    // Count interior creases, excluding the silhouette and background corners.
    for(let y=y0+2;y<=y1-2;y++)for(let x=x0+2;x<=x1-2;x++){
      const i=y*w+x,l=light[i]
      if(l<120||l>229)continue
      const r=p[i*4],g=p[i*4+1],b=p[i*4+2]
      if(Math.max(r,g,b)-Math.min(r,g,b)>36)continue
      if((white[i-2]&&white[i+2])||(white[i-2*w]&&white[i+2*w]))neutralFolds++
      if(white[i-1]||white[i+1]||white[i+w]||white[i-w])edges++
    }
    if(neutralFolds<size*.012||edges<size*.028)continue
    const score=.30*aspect+.25*(1-Math.abs(fill-.54))+
      .25*Math.min(1,neutralFolds/(size*.05))+.20*Math.min(1,edges/(size*.08))
    if(score>=.65)out.push({x:x0/w,y:y0/h,w:bw/w,h:bh/h,score:Math.round(score*100)/100})
  }
  return out
}

export const TTL=500
export function paperSequence(){
  let prev=null,count=0,last=-Infinity
  function invalid(status){
    prev=null;count=0
    return {status,box:null}
  }
  return {
    invalid,
    next(regions,at,now){
      if(!Number.isFinite(at)||at<=last||at>now+25||now-at>=TTL)return invalid('stale')
      if(at-last>=TTL)invalid('stale')
      last=at
      if(regions.length!==1)return invalid(regions.length?'ambiguous':'lost')
      const b=regions[0]
      const stable=prev && Math.hypot(b.x+b.w/2-prev.x-prev.w/2,b.y+b.h/2-prev.y-prev.h/2)
        < Math.max(.045,Math.min(b.w,prev.w)*.65)
      count=stable?count+1:1
      prev=b
      return count>=3?{status:'visible',box:b}:{status:'searching',box:null}
    }
  }
}
