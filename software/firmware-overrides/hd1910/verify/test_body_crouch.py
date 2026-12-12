import asyncio
import json
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
import start_trial

def pose(z, active=True, roll=0):
    return dict(method='robot.pose',params=dict(z=z,active=active,roll=roll,pitch=0))

class Gesture(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ns={'__name__':'test'}
        exec(start_trial.squat_bridge,self.ns)
        self.g=self.ns['DeepSquat']()
        self.t=time.monotonic()
        self.calls=[]
        async def record():
            self.calls.append(True)
        self.g.trigger=record

    def send(self,p,n):
        for _ in range(n):
            self.t+=.1
            self.g.feed(dict(method='robot.move',params={'vx':0}),self.t)
            self.g.feed(p,self.t)

    async def test_repeat(self):
        self.send(pose(-.025),7)
        self.send(pose(0),6)
        self.send(pose(-.025),60)
        await asyncio.sleep(0)
        self.assertEqual(len(self.calls),1)
        self.send(pose(0),6)
        self.send(pose(-.025),7)
        await asyncio.sleep(0)
        self.assertEqual(len(self.calls),2)

    async def test_cancel(self):
        for stop in [pose(0),pose(0,False),dict(method='robot.enable')]:
            self.send(pose(0),6)
            self.send(pose(-.025),6)
            self.send(stop,1)
            await asyncio.sleep(0)
        self.assertFalse(self.calls)

    async def test_other_inputs(self):
        for p in [pose(-.025,False),pose(-.005),pose(.01),pose(-.025,roll=.1)]:
            self.send(pose(0),6)
            self.send(p,8)
            await asyncio.sleep(0)
        self.assertFalse(self.calls)

    async def test_rpc(self):
        g=self.ns['DeepSquat']()
        self.ns['squat_ready']=lambda:None
        g.down=True
        writer=MagicMock()
        writer.drain=AsyncMock()
        reader=asyncio.StreamReader()
        ack=b'{"id":1,"result":{"accepted":true}}\n'
        reader.feed_data(ack*3)
        state=asyncio.StreamReader()
        sample=dict(method='robot.state',params=dict(policy='duck_squat_hold',safety=dict(limp=False,fallen=False,picked_up=False)))
        frame=json.dumps(sample).encode()+b'\n'
        state.feed_data(frame)
        async def release():
            await asyncio.sleep(.04)
            g.feed(pose(0),time.monotonic())
            state.feed_data(frame)
        with patch('asyncio.open_unix_connection',side_effect=[(reader,writer),(state,MagicMock())]) as connect:
            stream=MagicMock()
            stream.drain=AsyncMock()
            connect.side_effect=[(reader,writer),(state,stream)]
            g.last=time.monotonic()
            await asyncio.gather(g.trigger(),release())
        self.assertEqual([json.loads(c.args[0])['params']['skill'] for c in writer.write.call_args_list],
                         ['duck_squat_hold','duck_squat_hold','duck_squat_rise'])
        self.assertGreater(g.until,time.monotonic()+1)

    async def test_no_timer(self):
        self.send(pose(0),1)
        self.send(pose(-.010),1)
        await asyncio.sleep(0)
        self.assertEqual(self.calls,[True])

class SkillPair(unittest.TestCase):
    def test_register_repeat_remove(self):
        ns={'__name__':'offline'}
        exec(start_trial.install.split('\ntry:\n    main(ACTION)')[0],ns)
        rows={'crouch':dict(name='crouch',path='original')}
        calls=[]
        def rpc(method):
            if method=='robot.skills': return dict(skills=list(rows.values()))
            if method=='robot.policies': return dict(skills=list(rows),sitting=False)
            spec=ns['CALLS'][method]
            calls.append((method,spec['name']))
            if method=='robot.setSkill': rows[spec['name']]=spec
            elif method=='robot.removeSkill': del rows[spec['name']]
            else: self.fail(method)
            return dict(accepted=True)
        ns.update(rpc=rpc,preflight=lambda **kw:None,check_crouch=lambda:'original')
        with patch('time.sleep'):
            ns['configure_pair'](True)
            ns['configure_pair'](True)
            self.assertEqual(len(calls),2)
            self.assertEqual(rows['duck_squat_hold']['command'][0],1.)
            self.assertEqual(rows['duck_squat_rise']['command'][0],0.)
            ns['configure_pair'](False)
        self.assertEqual(list(rows),['crouch'])
