"""Repackage a local teacher archive or source directory. Never change the ONNX."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

RUNTIME = Path(__file__).with_name('deployment-runtime.json')
FILES = ['manifest.json', 'deployment-contract.json', 'policy.onnx']


def build(source, destination):
    if source.is_dir():
        data = {key: (source/key).read_bytes() for key in FILES}
    else:
        with ZipFile(source) as archive:
            data = {key: archive.read(key) for key in FILES}
    runtime = RUNTIME.read_bytes()
    if hashlib.sha256(data['policy.onnx']).hexdigest() != json.loads(runtime)['model_sha256']:
        raise ValueError('教师权重不符')
    meta = json.loads(data['manifest.json'])
    if meta['robot']['servos'] != 'hd1910' or (meta['obs_len'], meta['action_len']) != (61, 14):
        raise ValueError('关节或模型维度不符')
    contract = json.loads(data['deployment-contract.json'])
    if contract['commands']['body_pose']['ranges'][2:5] != [[-.005, .005], [-.05, .05], [-.05, .05]]:
        raise ValueError('原始动作合同不符')
    meta['name'] = 'HD1910-body-15deg-walk-head'
    data['manifest.json'] = json.dumps(meta, ensure_ascii=False).encode()
    data[RUNTIME.name] = runtime.strip()
    with ZipFile(destination, 'x', ZIP_DEFLATED) as output:
        for key, value in data.items():
            output.writestr(key, value)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('teacher', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.teacher, args.output)
