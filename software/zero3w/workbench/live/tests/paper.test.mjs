import test from 'node:test'
import assert from 'node:assert/strict'
import {paperRegions,paperSequence} from '../paper.mjs'

function pixels(width=160,height=90){
  const data=new Uint8ClampedArray(width*height*4)
  for(let i=0;i<data.length;i+=4)data.set([192,202,207,255],i)
  return {width,height,data}
}
function patch(f,cx,cy,fold=true){
  for(let y=-12;y<=12;y++)for(let x=-13;x<=13;x++){
    if(Math.abs(x)+Math.abs(y)>19)continue
    const gray=fold&&Math.abs((x+y+28)%7)<2?180:252
    f.data.set([gray,gray,gray,255],4*((cy+y)*f.width+cx+x))
  }
}
test('crease and shape checks reject a blank frame and a flat white disk',()=>{
  const a=pixels()
  assert.deepEqual(paperRegions(a),[])
  patch(a,28,30,false)
  assert.deepEqual(paperRegions(a),[])
  assert.deepEqual(paperRegions({width:12,height:24}),[])
})
test('independent folded patches in portrait and landscape frames',()=>{
  for(const frame of [pixels(),pixels(92,164)]){
    patch(frame,26,24)
    const [box]=paperRegions(frame)
    assert(box.score>=.65&&box.score<=1)
    assert(Math.abs((box.x+box.w/2)*frame.width-26)<1)
    patch(frame,66,63)
    assert.equal(paperRegions(frame).length,2)
  }
})
const a={x:.1,y:.4,w:.12,h:.18,score:.89}
test('three consecutive measurements then immediate loss and fresh reacquisition',()=>{
  const f=paperSequence()
  for(const [at,status] of [[100,'searching'],[200,'searching'],[300,'visible']])
    assert.equal(f.next([a],at,at).status,status)
  assert.deepEqual(f.next([],400,400),{status:'lost',box:null})
  assert.equal(f.next([a],500,500).status,'searching')
  assert.deepEqual(f.next([a,a],600,600),{status:'ambiguous',box:null})
  assert.equal(f.next([a],700,700).status,'searching')
  assert.equal(f.next([a],800,800).status,'searching')
  assert.equal(f.next([{...a,x:.75}],900,900).status,'searching')
})
test('future, expired, duplicate and reversed frames cannot refresh a target',()=>{
  for(const stamp of [NaN,0,100,300,630]){
    const f=paperSequence()
    for(const t of [100,200,300])f.next([a],t,t)
    assert.deepEqual(f.next([a],stamp,600),{status:'stale',box:null})
    assert.equal(f.next([a],701,701).status,'searching')
  }
})
test('pause and 500ms sampling gap both revoke lock',()=>{
  const f=paperSequence()
  for(const t of [1,101,201])f.next([a],t,t)
  assert.deepEqual(f.invalid('paused'),{status:'paused',box:null})
  assert.equal(f.next([a],301,301).status,'searching')
  f.next([a],401,401)
  assert.equal(f.next([a],501,501).status,'visible')
  assert.equal(f.next([a],1001,1001).status,'searching')
})
