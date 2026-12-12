"""Installer helpers embedded into start_trial. The original crouch is left intact."""
def configure_pair(add):
    specs = pair_specs(check_crouch())
    rows = {r['name']:r for r in rpc('robot.skills')['skills']}
    for r in specs:
        old=rows.get(r['name'])
        check(old is None or matches(old,r),'已有同名不同参数的技能 '+r['name'])
    changes=[r for r in specs if (r['name'] in rows)!=add]
    if changes:
        print('2 秒后'+('登记' if add else '清理')+'摇杆专用深蹲技能，保持卸力',flush=True)
        time.sleep(2)
    for spec in changes:
        preflight(require_stand=False)
        name=spec['name']
        method='robot.setSkill' if add else 'robot.removeSkill'
        CALLS[method]=spec if add else {'name':name}
        result=rpc(method)
        check(result.get('accepted') is True,str(result.get('reason') or '技能登记失败'))
        deadline=time.monotonic()+15
        while True:
            pol=rpc('robot.policies')
            row=next((s for s in rpc('robot.skills')['skills'] if s['name']==name),None)
            if (name in pol['skills'])==add and (matches(row,spec) if add else row is None) and not pol.get('change_error'):
                break
            check(time.monotonic()<deadline,str(pol.get('change_error') or '技能重载超时'))
            time.sleep(.4)
    if add:
        verify_pair(specs)
