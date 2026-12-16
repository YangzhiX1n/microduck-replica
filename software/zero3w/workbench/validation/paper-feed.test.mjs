import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'

// Exercise the exact listener, with time controlled independently of the viewer.
const code=readFileSync(new URL('../microduck-3w/client/index.js',import.meta.url),'utf8')
const origin='http://127.0.0.1:43561'
function panel(){
  let now=1800000000000, listener, watch
  const elements=new Map()
  const strip={dataset:{},querySelector(key){
    if(!elements.has(key))elements.set(key,{})
    return elements.get(key)
  },remove(){}}
  const document={createElement:()=>strip,addEventListener(){},removeEventListener(){}}
  const root={querySelector:()=>({after(){}})}
  const viewer={closed:false}
  const window={opener:viewer,location:{origin:'http://127.0.0.1:14177'},
    addEventListener(t,fn){listener=fn},removeEventListener(){listener=null}}
  const attach=vm.runInNewContext(code.slice(code.indexOf('function attachReplay('))+'\nattachReplay',
    {window,document,Date:class extends Date{static now(){return now}},
     setInterval(fn){watch=fn},clearInterval(){watch=null}})
  const detach=attach(root)
  const packet={type:'microduck.paper.v1',source:'synthetic',executed:false,status:'visible',clock:'capture',
    at:now,seq:1,clipMs:null,box:{x:.3,y:.2,w:.2,h:.1,score:.91}}
  return {
    strip,viewer,packet,
    push(data={},route={}){listener({origin,source:viewer,data:{...packet,...data},...route})},
    tick(ms){now+=ms;watch()},
    text(field){return strip.querySelector('[data-'+field+']').textContent},
    close(){detach();assert.equal(watch,null);assert.equal(listener,null)}
  }
}
test('foreign origins, unrelated windows, device packets and executed actions have no effect',()=>{
  const p=panel()
  p.push({},{origin:'https://example.org'})
  p.push({},{source:{closed:false}})
  p.push({source:'studio'})
  p.push({executed:true})
  assert(p.strip.hidden)
  p.push()
  assert.equal(p.text('score'),'91%')
  p.push({seq:2,status:'paused'},{origin:'http://127.0.0.1:43562'})
  assert.equal(p.strip.dataset.state,'visible')
  p.close()
})
test('repeated heartbeat cannot keep a frame alive or revive a paused target',()=>{
  const p=panel()
  p.push()
  p.tick(499)
  p.push()
  p.tick(1)
  assert.equal(p.strip.dataset.state,'stale')
  assert.equal(p.text('center'),'—')
  p.push({seq:2,status:'paused',box:null,at:null})
  p.push()
  assert.equal(p.strip.dataset.state,'paused')
  p.close()
})
test('out-of-bounds boxes, old/future timestamps and missing clip time clear values',()=>{
  for(const bad of [{box:{x:.97,y:.5,w:.1,h:.2,score:.93}},
     {box:null},{at:1800000000026},{at:1799999999500},{source:'recording'}]){
    const p=panel()
    p.push(bad)
    assert.equal(p.strip.dataset.state,'stale')
    assert.equal(p.text('score'),'—')
    p.close()
  }
})
test('loss invalidates position and sender disappearance expires recording results',()=>{
  const p=panel()
  p.push()
  p.push({seq:2,at:p.packet.at+1,status:'lost',box:null})
  assert.equal(p.text('center'),'—')
  p.push({seq:3,at:p.packet.at+2,source:'recording',clipMs:1730})
  assert.equal(p.text('at'),'1.73 s')
  p.viewer.closed=true
  p.tick(5)
  assert.equal(p.strip.dataset.state,'stale')
  p.close()
})
