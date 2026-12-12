"""Offline tests only, using synthetic state and fake request streams."""
import asyncio
import contextlib
import copy
import json
import unittest
from unittest.mock import patch
import start_trial

mod = {'__name__':'bridge_test'}
exec(start_trial.bridge,mod)
profile = dict(before=dict(build='replica-0232-feetech-control.69',phase='control',mode='motion',
    homed=False,home_recovery=False,policy_enabled=False,all_joints_fresh=True,
    native=dict(torque_enabled=False,torque_state_confirmed=False,imu_mount_verified=True,imu_ready=True)),
    frames=[dict(policy='held',safety=dict(limp=True,fallen=True,picked_up=False,gravity=[-1,0,0]),
                 imu=dict(gyro=[0,0,0]),joints=[0]*15)])


class Output:
    def __init__(self):
        self.sent = []

    def write(self, line):
        self.sent.append(json.loads(line))

    def is_closing(self):
        return False

    async def drain(self):
        pass


class BridgeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bus = copy.deepcopy(profile['before'])
        self.bus['loaded_models']={'stand':dict(path=mod['MODEL'],sha256=mod['SHA'])}
        self.frame = copy.deepcopy(profile['frames'][0])
        self.frame['t_ns']=0
        self.answers={'robot.busStatus':self.bus,'robot.health':{'healthy':True},
            'robot.policies':dict(enabled=True,mode='walk',sitting=False,skills=['stand_test']),
            'robot.skills':dict(skills=[dict(path=mod['MODEL'],name='stand_test',duration=4.,
                                             action_scale=1,gain_ratio=1)])}
        ctx=patch.dict(mod,rpc=self.answers.__getitem__,request=lambda _:contextlib.nullcontext(),
                       frames=lambda _:iter([self.frame,dict(self.frame,t_ns=100000000)]))
        ctx.start()
        self.addCleanup(ctx.stop)

    def prepared(self):
        self.bus['homed']=True
        self.bus['native'].update(torque_enabled=True,torque_state_confirmed=True)
        self.frame['safety']['limp']=False

    def test_install(self):
        compile(start_trial.install,'install','exec')

    def test_angles(self):
        for g in [[1,0,0],[0,1,0],[0,-1,0],[-1,0,0]]:
            self.frame['safety']['gravity']=g
            self.assertEqual(mod['route']('robot.init'),'robot.do')
        self.prepared()
        for g in [[1,0,0],[0,1,0],[0,-1,0],[-1,0,0]]:
            self.frame['safety']['gravity']=g
            self.assertEqual(mod['route']('robot.enable'),'robot.do')

    def test_refuse(self):
        self.frame['imu']['gyro']=[1,0,0]
        with self.assertRaises(ValueError):
            mod['route']('robot.init')
        self.frame['imu']['gyro']=[0,0,0]
        self.prepared()
        for k,v in [('picked_up',True),('limp',True)]:
            with patch.dict(self.frame['safety'],{k:v}), self.assertRaises(ValueError):
                mod['route']('robot.enable')
        self.frame['policy']='homing'
        with self.assertRaises(ValueError):
            mod['route']('robot.enable')
        self.bus['policy_enabled']=True
        self.assertEqual(mod['route']('robot.enable'),'robot.enable')

    def test_inclined(self):
        for g in [[0,0,-1],[.6,0,-.8],[0,.8,-.6]]:
            self.frame['safety'].update(gravity=g, fallen=False)
            self.assertEqual(mod['route']('robot.init'),'robot.init')
            self.assertEqual(mod['route']('robot.enable'),'robot.init')
        self.prepared()
        with self.assertRaises(ValueError):
            mod['route']('robot.enable')

    def test_skill_independent(self):
        self.bus['loaded_models']['stand']=None
        self.assertEqual(mod['route']('robot.init'),'robot.do')
        self.answers['robot.skills']['skills'][0]['path']='unknown'
        with self.assertRaises(ValueError):
            mod['route']('robot.init')

    async def test_start(self):
        up,down=Output(),Output()
        reader=asyncio.StreamReader()
        task=asyncio.create_task(mod['outgoing'](reader,up,down,mod['route']))
        for i,m in enumerate(['robot.init','robot.enable','robot.relax']):
            if i==1:
                self.prepared()
                self.frame['safety'].update(fallen=False,gravity=[0,0,-1])
            params={'toggle':True,'on':False} if m=='robot.enable' else {}
            reader.feed_data(mod['encode'](dict(jsonrpc='2.0',method=m,id=i+1,params=params)))
            for _ in range(100):
                if len(up.sent)+len(down.sent)==i+1:
                    break
                await asyncio.sleep(.005)
        reader.feed_eof()
        await task
        self.assertFalse(down.sent)
        self.assertEqual([x['method'] for x in up.sent],['robot.do','robot.enable','robot.relax'])
        self.assertEqual(up.sent[0]['params'],{'skill':'stand_test'})
        self.assertEqual([x['id'] for x in up.sent],[1,2,3])


if __name__=='__main__':
    unittest.main()
