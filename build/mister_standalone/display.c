// First-boot selector for the Mr. Fusion XRGB8888 simple framebuffer.
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/kd.h>
#include <termios.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include "screens.h"

enum { TIMEOUT=30, DEVICES=32 };
static struct fb_var_screeninfo mode;
static struct fb_fix_screeninfo info;

// Return true only for explicit confirmation. Ignore repeats and releases.
static int handle(struct input_event e, int *axis, int64_t *deadline) {
    int step=0;
    if (e.type==EV_KEY && e.value==1) {
        *deadline=0;
        switch (e.code) {
        case KEY_1 ... KEY_5: choice=e.code-KEY_1; break;
        case KEY_UP: case KEY_LEFT: case BTN_DPAD_UP: case BTN_DPAD_LEFT: step=-1; break;
        case KEY_DOWN: case KEY_RIGHT: case BTN_DPAD_DOWN: case BTN_DPAD_RIGHT: step=1; break;
        case KEY_ENTER: case KEY_KPENTER: case BTN_START: case BTN_SOUTH:
        case BTN_EAST: case BTN_TRIGGER: case BTN_THUMB: return 1;
        }
    } else if (e.type==EV_ABS && (e.code==ABS_HAT0X || e.code==ABS_HAT0Y ||
                                   e.code==ABS_X || e.code==ABS_Y)) {
        // Axis entries are indexed by code. Ignore unrelated ABS devices.
        if (!axis[e.code*4+3]) return 0;
        int *state=axis+e.code*4;
        int dir=(e.value>state[1])-(e.value<state[0]);
        if (dir!=state[2]) step=dir;
        if (step) *deadline=0;
        state[2]=dir;
    }
    choice=(choice+5+step)%5;
    return 0;
}

// The Linux virtual console also delivers keyboard input without event nodes.
// Medium raw mode gives single-byte Linux key codes for all menu keys.
static int console_open(struct termios *saved, int *mode) {
    int fd=open("/dev/tty1",O_RDONLY|O_NONBLOCK|O_NOCTTY);
    if (fd<0) return -1;
    if (tcgetattr(fd,saved)==0 && ioctl(fd,KDGKBMODE,mode)==0) {
        struct termios raw=*saved;
        cfmakeraw(&raw);
        if (tcsetattr(fd,TCSAFLUSH,&raw)==0) {
            if (ioctl(fd,KDSKBMODE,K_MEDIUMRAW)==0) return fd;
            tcsetattr(fd,TCSAFLUSH,saved);
        }
    }
    close(fd);
    return -1;
}

static int menu_key(int code) {
    return (code>=KEY_1 && code<=KEY_5) || code==KEY_UP || code==KEY_DOWN ||
           code==KEY_LEFT || code==KEY_RIGHT || code==KEY_ENTER || code==KEY_KPENTER;
}

static int64_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec*1000LL+t.tv_nsec/1000000;
}

// Compose in RAM so a countdown tick cannot briefly erase the menu.
static unsigned char *framebuffer;
static void present(void) {
    for (int y=0; y<height; ++y)
        memcpy(framebuffer+(size_t)y*info.line_length,line(y),width*4);
}

int main(int argc, char **argv) {
    int fb=open("/dev/fb0",O_RDWR);
    if (fb<0 ||
        ioctl(fb,FBIOGET_VSCREENINFO,&mode) || ioctl(fb,FBIOGET_FSCREENINFO,&info) ||
        mode.bits_per_pixel!=32 || mode.red.offset!=16 || mode.green.offset!=8 ||
        mode.blue.offset || !mode.xres || !mode.yres || info.line_length<mode.xres*4 ||
        (uint64_t)info.line_length*mode.yres>info.smem_len) return 1;
    framebuffer=mmap(NULL,info.smem_len,PROT_WRITE|PROT_READ,MAP_SHARED,fb,0);
    if (framebuffer==MAP_FAILED) return 1;
    if (!setup("/etc/setup.ttf",mode.xres,mode.yres,mode.xres*4)) return 1;
    pixels=malloc((size_t)pitch*height);
    if (!pixels) return 1;
    if (argc>1) {
        if (screen(argv[1])) return 1;
        present();
        return 0;
    }
    struct termios saved;
    int kbmode, tty=console_open(&saved,&kbmode);
    struct pollfd devices[DEVICES+1];
    devices[DEVICES]=(struct pollfd){tty,POLLIN,0};
    // A keyboard can appear on both paths. Use the first one that delivers
    // a menu key, while continuing to process every gamepad independently.
    enum { UNDECIDED, EVENT, CONSOLE } keyboard=UNDECIDED;
    unsigned char held[128]={0};
    FILE *report=fopen("/mnt/data/AV-INPUT.TXT","w");
    if (report) fprintf(report,"Console keyboard: %s\n",tty>=0?"ready":"unavailable");
    int axes[DEVICES][(ABS_HAT0Y+1)*4]={0};
    for (int n=0;n<DEVICES;n++) devices[n]=(struct pollfd){-1,POLLIN,0};
    draw(TIMEOUT);
    present();
    int64_t end=now()+TIMEOUT*1000, scan=0;
    int last=TIMEOUT, previous=0;
    for (;;) {
        int64_t t=now();
        if (end && t>=end) { choice=0; break; }
        int seconds=end ? (end-t+999)/1000 : 0;
        if (seconds!=last || previous!=choice) {
            draw(seconds);
            present();
            previous=choice;
            last=seconds;
        }
        if (t>=scan) {
            scan=t+1000;
            for (int n=0;n<DEVICES;n++) if (devices[n].fd<0) {
                char path[64];
                snprintf(path,sizeof path,"/dev/input/event%d",n);
                int fd=open(path,O_RDONLY|O_NONBLOCK);
                if (fd<0) continue;
                devices[n].fd=fd;
                unsigned char keys[KEY_MAX/8+1]={0};
                ioctl(fd,EVIOCGBIT(EV_KEY,sizeof keys),keys);
                if (report) fprintf(report,"%s arrows=%d enter=%d\n",path,
                    !!(keys[KEY_UP/8] & (1<<(KEY_UP%8))),
                    !!(keys[KEY_ENTER/8] & (1<<(KEY_ENTER%8))));
                int pad=0;
                for (int k=BTN_JOYSTICK;k<=BTN_THUMBR;k++) pad |= keys[k/8] & (1<<(k%8));
                for (int k=0;k<=ABS_HAT0Y;k++) {
                    struct input_absinfo a;
                    int *s=axes[n]+4*k;
                    s[3]=0;
                    if ((!pad && k<ABS_HAT0X) || ioctl(fd,EVIOCGABS(k),&a) || a.maximum<=a.minimum) continue;
                    int margin=(a.maximum-a.minimum)/4;
                    s[0]=a.minimum+margin+1;
                    s[1]=a.maximum-margin-1;
                    s[2]=0;
                    s[3]=1;
                }
            }
        }
        if (poll(devices,DEVICES+1,100)<=0) continue;
        for (int n=0;n<DEVICES;n++) {
            if (devices[n].revents & (POLLHUP|POLLERR|POLLNVAL)) {
                close(devices[n].fd);
                devices[n].fd=-1;
            } else if (devices[n].revents & POLLIN) {
                struct input_event events[32];
                int bytes=read(devices[n].fd,events,sizeof events);
                for (int i=0;i<bytes/(int)sizeof events[0];i++) {
                    if (events[i].type==EV_KEY && events[i].value==1 && menu_key(events[i].code)) {
                        if (keyboard==CONSOLE) continue;
                        keyboard=EVENT;
                    }
                    if (handle(events[i],axes[n],&end)) goto done;
                }
            }
        }
        if (devices[DEVICES].revents & POLLIN) {
            unsigned char buf[64];
            int bytes=read(tty,buf,sizeof buf);
            for (int i=0;i<bytes;i++) {
                int key=buf[i]&127;
                if (buf[i]&128) { held[key]=0; continue; }
                if (!key || held[key] || keyboard==EVENT) continue;
                held[key]=1;
                if (menu_key(key)) keyboard=CONSOLE;
                struct input_event event={.type=EV_KEY,.code=key,.value=1};
                if (handle(event,NULL,&end)) goto done;
            }
        }
    }
done:
    if (tty>=0) {
        ioctl(tty,KDSKBMODE,kbmode);
        tcsetattr(tty,TCSAFLUSH,&saved);
        close(tty);
    }
    if (report) {
        fprintf(report,"Keyboard path: %s\nSelection: %s\n",
                keyboard==EVENT?"event":keyboard==CONSOLE?"console":"none",
                end?"timeout":"confirmed");
        fclose(report);
    }
    puts(((const char *[]){"1080p","1200p","1280p","1440p","1600p"})[choice]);
    return 0;
}
