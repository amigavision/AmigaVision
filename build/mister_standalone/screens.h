// Rasterize outlines directly at the framebuffer's pixel size. Only layout
// coordinates use the 1280x720 reference grid. No image is resized.
#define STB_TRUETYPE_IMPLEMENTATION
#include <stb_truetype.h>
#include <string.h>

enum { BLUE=0x4182e4, WHITE=0xffffff, INK=0x102850 };
static stbtt_fontinfo font;
static unsigned char font_data[262144];
static unsigned char *pixels;
static int width, height, pitch, choice;
static float scale;

static int setup(const char *path, int w, int h, int stride) {
    FILE *f=fopen(path,"rb");
    if (!f) return 0;
    size_t size=fread(font_data,1,sizeof font_data,f);
    fclose(f);
    if (!size || size==sizeof font_data || !stbtt_InitFont(&font,font_data,0)) return 0;
    width=w; height=h; pitch=stride;
    scale=fminf(w/1280.f,h/720.f);
    return 1;
}

static uint32_t *line(int y) {
    return (uint32_t *)(pixels+(size_t)y*pitch);
}

static void fill(int x,int y,int w,int h,uint32_t color) {
    for (int j=y;j<y+h;j++) {
        uint32_t *row=line(j);
        for (int i=x;i<x+w;i++) row[i]=color;
    }
}

static void glyph(int code,float s,int x,int y,int fg,int bg) {
    int w,h,dx,dy;
    unsigned char *mask=stbtt_GetCodepointBitmap(&font,s,s,code,&w,&h,&dx,&dy);
    if (!mask) return;
    x+=dx; y+=dy;
    for (int j=0;j<h;j++) {
        if (y+j<0 || y+j>=height) continue;
        uint32_t *row=line(y+j);
        for (int i=0;i<w;i++) {
            if (x+i<0 || x+i>=width) continue;
            int a=mask[j*w+i];
            if (!a) continue;
            int color=0;
            for (int shift=0;shift<=16;shift+=8) {
                int l=(fg>>shift)&255, r=(bg>>shift)&255;
                color |= ((l*a+r*(255-a)+127)/255)<<shift;
            }
            row[x+i]=color;
        }
    }
    stbtt_FreeBitmap(mask,NULL);
}

// Offsets relative to screen centre. Zero horizontal offset centres the line.
static void label(int x,int y,int em,const char *str,int selected) {
    float s=stbtt_ScaleForMappingEmToPixels(&font,roundf(em*scale));
    int units=0,advance;
    for (const char *p=str;*p;p++) {
        stbtt_GetCodepointHMetrics(&font,*p,&advance,NULL);
        units+=advance;
    }
    float pen=width*.5f+(x ? x*scale : -units*s*.5f);
    int baseline=lroundf(height*.5f+(y+em*.35f)*scale);
    for (const char *p=str;*p;p++) {
        glyph(*p,s,lroundf(pen),baseline,selected?INK:WHITE,selected?WHITE:BLUE);
        stbtt_GetCodepointHMetrics(&font,*p,&advance,NULL);
        pen+=advance*s;
    }
}

static void logo(int y,int w) {
    float s=w*scale/(412*64);
    glyph(0xe000,s,lroundf((width-w*scale)/2),lroundf(height*.5f+y*scale+21*64*s),WHITE,BLUE);
}

static void draw(int seconds) {
    static const char *modes[]={"1080p / 4K TV","1200p","1280p","1440p","1600p"};
    fill(0,0,width,height,BLUE);
    logo(-275,618);
    label(0,-196,32,"Choose your HDMI resolution",0);
    for (int i=0;i<5;i++) {
        int y=-87+56*i;
        if (i==choice) fill(width/2-lroundf(260*scale),height/2+lroundf((y-25)*scale),
                            lroundf(520*scale),lroundf(50*scale),WHITE);
        char digit[]={'1'+i,0};
        label(-90,y,28,digit,i==choice);
        label(-34,y,28,modes[i],i==choice);
    }
    label(0,201,24,"Choose with the controller, arrow keys or 1-5",0);
    label(0,237,24,"Press A, B, Start or Enter to confirm",0);
    if (!seconds) return;
    char timer[80];
    snprintf(timer,sizeof timer,"1080p will be selected after %d second%s",seconds,seconds==1?"":"s");
    label(0,300,26,timer,0);
}

static int screen(const char *name) {
    static const char *steps[]={"Starting setup","Mounting AmigaVision","Checking AmigaVision files",
        "Unpacking MiSTer","Copying and verifying Linux","Setting the HDMI mode","Checking the SD card layout",
        "Unmounting AmigaVision","Checking exFAT before expansion","Expanding exFAT","Updating the partition table",
        "Installing the bootloader","Copying the menu and scripts","Setting the network address"};
    fill(0,0,width,height,BLUE);
    if (!strcmp(name,"splash")) {
        logo(0,824);
        label(0,93,24,"MiSTer Fusion Installer by Michael Smith",0);
        return 0;
    }
    logo(-107,824);
    const char *title,*detail="Please leave the power on until MiSTer restarts";
    char message[120];
    if (!strcmp(name,"install")) title="Installing MiSTer and AmigaVision";
    else if (!strcmp(name,"resize")) title="Expanding MiSTer storage to fill the SD card";
    else if (!strcmp(name,"finish")) {
        title="Installing the MiSTer bootloader";
        detail="MiSTer will restart into AmigaVision";
    } else {
        int n=atoi(name);
        if (n<1 || n>14) return 1;
        snprintf(message,sizeof message,"Setup stopped at step %02d - %s",n,steps[n-1]);
        title=message;
        detail=(n>=2 && n<=9) || n>=13 ? "Power off and check MRFUSION for AV-ERROR.TXT" :
                                         "Power off and report this step number";
    }
    label(0,50,26,title,0);
    label(0,112,24,detail,0);
    return 0;
}
