"""Build only in an isolated control.69 copy. Never edit the upstream checkout."""
from hashlib import sha256
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
dst = Path(sys.argv[1]).resolve(strict=True)
if dst.parts[-3:] != ("src", "tof", "vendor") or not dst.parents[2].name.startswith("3w-j6."):
    raise SystemExit("expected an isolated 3w-j6.*/src/tof/vendor")
vendor = dst
hashes = {
    "probe.c": "f8f60cdcea960a333813eb5c3404a99a2660395b4fd9c4439a99619a4eb89ddb",
    "platform.c": "c2f1c7eab1b6674e9627e749183dd02088c9a588cfe9b0d7003c3677d5776d25",
    "vl53l5cx/shim.c": "fe4d6e3c6031dd917aad8d439af26bbe4f3023b58ca3f50152c63a284094fc08",
}
files = {}
for name, expected in hashes.items():
    data = (vendor / name).read_bytes()
    if sha256(data).hexdigest() != expected or not (dst / name).resolve().is_relative_to(dst):
        raise SystemExit("check source revision for " + name)
    files[name] = data.decode()

probe = files["probe.c"]
start = probe.index("/* Write a 16-bit register")
end = probe.index("\n}", probe.index("int tof_probe_id("))
files["probe.c"] = probe[:start] + (here / "j6.c").read_text() + """
int tof_probe_id(const char *dev_path, uint8_t addr_7bit,
                 uint8_t *device_id, uint8_t *revision_id)
{
    return j6_probe(dev_path, addr_7bit, device_id, revision_id);""" + probe[end:]
p = files["platform.c"]
a = p.index("{", p.index("static uint8_t xfer("))
b = p.index("\n}", a)
files["platform.c"] = p[:a] + """{
    extern int j6_xfer(struct i2c_msg *, int);
    (void)p;
    return j6_xfer(msgs, n) ? 255 : 0;""" + p[b:]
shim = "vl53l5cx/shim.c"
files[shim] = files[shim].replace("dev.platform.fd = open(dev_path, O_RDWR);",
    "extern int j6_dup(void);\n    (void)dev_path;\n    dev.platform.fd = j6_dup();")
for name, text in files.items():
    (dst / name).write_text(text)
