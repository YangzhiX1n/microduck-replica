/* ZERO 3W, C1 J6 only. The tofd worker owns both lines for its lifetime.
 * The kernel implements open drain: 1 releases the line, never drives it high.
 * The only chip descriptor comes from systemd OpenFile, not a new device ACL.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/gpio.h>
#include <linux/i2c.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

enum { SDA = 1, SCL = 2, BOTH = 3, SENSOR = 0x29 };
static int lines = -1;

static void release_j6(void) {
    if (lines < 0) return;
    struct gpio_v2_line_config input = { .flags = GPIO_V2_LINE_FLAG_INPUT };
    ioctl(lines, GPIO_V2_LINE_SET_CONFIG_IOCTL, &input);
    close(lines);
    lines = -1;
}

static int acquire(void) {
    if (lines >= 0) return 0;
    const char *names = getenv("LISTEN_FDNAMES"), *pid = getenv("LISTEN_PID");
    const char *count = getenv("LISTEN_FDS");
    if (!names || strcmp(names, "gpio-j6") || !pid || atoi(pid) != getpid() ||
        !count || strcmp(count,"1") || geteuid() == 0) return -1;
    struct gpiochip_info chip = {0};
    if (ioctl(3, GPIO_GET_CHIPINFO_IOCTL, &chip) || strcmp(chip.label, "gpio3")) return -1;
    struct gpio_v2_line_request r = {.offsets={20,11}, .num_lines=2, .consumer="tofd-J6"};
    for (int i=0; i<2; ++i) {
        struct gpio_v2_line_info l = {.offset=r.offsets[i]};
        if (ioctl(3, GPIO_V2_GET_LINEINFO_IOCTL, &l) ||
            strcmp(l.name, i ? "PIN_29" : "PIN_7") ||
            l.flags & (GPIO_V2_LINE_FLAG_USED | GPIO_V2_LINE_FLAG_OUTPUT)) return -1;
    }
    r.config.flags = GPIO_V2_LINE_FLAG_OUTPUT | GPIO_V2_LINE_FLAG_OPEN_DRAIN;
    r.config.num_attrs = 1;
    r.config.attrs[0].attr.id = GPIO_V2_LINE_ATTR_ID_OUTPUT_VALUES;
    r.config.attrs[0].attr.values = r.config.attrs[0].mask = BOTH;
    if (ioctl(3, GPIO_V2_GET_LINE_IOCTL, &r)) return -1;
    lines = r.fd;
    close(3);
    if (atexit(release_j6)) { release_j6(); return -1; }
    usleep(5000);
    return 0;
}

static uint64_t now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000ULL + t.tv_nsec;
}

static void pause_edge(void) {
    uint64_t until = now_ns() + 1500;
    while (now_ns() < until) {}
}

static int read_bus(void) {
    struct gpio_v2_line_values v = {.mask=BOTH};
    return ioctl(lines, GPIO_V2_LINE_GET_VALUES_IOCTL, &v) ? -1 : (int)v.bits;
}

static int set_lines(unsigned mask, unsigned bits) {
    struct gpio_v2_line_values v = {.mask=mask, .bits=bits & mask};
    return ioctl(lines, GPIO_V2_LINE_SET_VALUES_IOCTL, &v);
}

/* Always sample SCL after releasing it, including during clock stretching. */
static int high(void) {
    if (set_lines(SCL,SCL)) return -1;
    pause_edge();
    int v = read_bus();
    if (v >= 0 && !(v & SCL)) {
        uint64_t until = now_ns()+2000000;
        do { v = read_bus(); } while (v >= 0 && !(v & SCL) && now_ns()<until);
    }
    return v < 0 || !(v & SCL) ? -1 : v;
}

static int start_bus(void) {
    if (set_lines(SDA,SDA)) return -1;
    pause_edge();
    if (high() != BOTH || set_lines(SDA,0)) return -1;
    pause_edge();
    return set_lines(SCL,0);
}

static int stop_bus(void) {
    int rc = set_lines(SCL,0);
    rc |= set_lines(SDA,0);
    pause_edge();
    if (high()<0) rc=-1;
    rc |= set_lines(BOTH,BOTH);
    pause_edge();
    return rc || read_bus()!=BOTH ? -1 : 0;
}

static int clock_bit(int d) {
    if (set_lines(SDA,d ? SDA : 0)) return -1;
    pause_edge();
    int v=high();
    if (set_lines(SCL,0) || v<0) return -1;
    return v & SDA;
}

static int send_byte(uint8_t x) {
    for (int k=7; k>=0; --k) {
        int b=(x>>k)&1;
        if (clock_bit(b)!=b) return -1;
    }
    return clock_bit(1)==0 ? 0 : -1;
}

static int recv_byte(uint8_t *out, int last) {
    uint8_t x=0;
    for (int i=0; i<8; ++i) {
        int b=clock_bit(1);
        if (b<0) return -1;
        x=(x<<1)|b;
    }
    *out=x;
    return clock_bit(last)==last ? 0 : -1;
}

/* One write or a register pointer followed by a repeated-start read. */
int j6_xfer(struct i2c_msg *m, int n) {
    if (lines<0 || (n!=1 && n!=2) || m[0].addr!=SENSOR || m[0].flags!=0 ||
        (n==2 && (m[1].addr!=SENSOR || m[1].flags!=I2C_M_RD))) return -1;
    for (int i=0; i<n; i++) {
        if (start_bus() || send_byte((SENSOR<<1)|i)) goto fail;
        for (int j=0; j<m[i].len; j++) {
            if (i ? recv_byte(&m[i].buf[j], j==m[i].len-1) : send_byte(m[i].buf[j]))
                goto fail;
        }
    }
    return stop_bus();
fail:
    stop_bus();
    return -1;
}

int j6_dup(void) { return lines<0 ? -1 : dup(lines); }

int j6_probe(const char *path, uint8_t addr, uint8_t *device, uint8_t *revision) {
    if (strcmp(path,"/dev/gpiochip3") || addr!=SENSOR || acquire()) return -1;
    uint8_t page[]={0x7f,0xff,0}, idx[]={0,0}, id[2]={0};
    struct i2c_msg select={.addr=SENSOR,.len=3,.buf=page};
    struct i2c_msg query[2]={{.addr=SENSOR,.len=2,.buf=idx},
        {.addr=SENSOR,.flags=I2C_M_RD,.len=2,.buf=id}};
    for (int i=0; i<4; ++i) {
        if (i) usleep(80000);
        if (read_bus()!=BOTH) continue;
        page[2]=0;
        int rc=j6_xfer(&select,1);
        if (!rc) rc=j6_xfer(query,2);
        page[2]=2;
        if (!j6_xfer(&select,1) && !rc && id[0]==0xf0 && id[1]==2) {
            *device=id[0];
            *revision=id[1];
            return 0;
        }
    }
    return -1;
}
