// Grow only our freshly prepared, single-FAT exFAT layout. Both the FAT
// and the one-cluster allocation bitmap have room for a full MBR card.
#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "exFAT check failed: %s\n", #x); exit(1); } } while (0)
// Builder and ARM target are little endian.
static uint32_t get32(unsigned char *p) {
    uint32_t n;
    memcpy(&n, p, 4);
    return n;
}
static uint32_t checksum(unsigned char *b) {
    uint32_t sum = 0;
    for (int i = 0; i < 11*512; i++)
        if (i != 106 && i != 107 && i != 112)
            sum = ((sum >> 1) | (sum << 31)) + b[i];
    return sum;
}

int main(int argc, char **argv) {
    int verify = argc == 5 && !strcmp(argv[4], "--check");
    CHECK(argc == 4 || verify);
    uint64_t old = strtoull(argv[2], NULL, 10), end = strtoull(argv[3], NULL, 10);
    CHECK(old <= end && end <= UINT32_MAX - 262144);
    int fd = open(argv[1], verify ? O_RDONLY : O_RDWR);
    CHECK(fd >= 0 && lseek(fd, 0, SEEK_END) == (off_t)old*512);
    unsigned char boot[2][6144], root[512];
    CHECK(pread(fd, boot, sizeof boot, 0) == sizeof boot);
    unsigned char *b = boot[0];
    CHECK(!memcmp(b+3, "EXFAT   ", 8) && b[108]==9 && b[109]==11 && b[110]==1);
    CHECK(!(b[106] & 6) && get32(b+72)==old && !get32(b+76));
    uint32_t fat=get32(b+80), heap=get32(b+88), count=get32(b+92), dir=get32(b+96);
    CHECK(fat>=24 && heap>fat && heap<old && get32(b+84)<=heap-fat);
    CHECK(count==(old-heap)/2048 && dir>=2 && dir<count+2);
    uint32_t next=(end-heap)/2048;
    uint32_t length=(next+2+127)/128;
    CHECK(length<=heap-fat && next<=8*1024*1024);
    if (length<get32(b+84)) length=get32(b+84);
    off_t offset=(off_t)heap*512 + (off_t)(dir-2)*1048576;
    CHECK(pread(fd, root, sizeof root, offset)==sizeof root);
    int i=0;
    while (i<512 && root[i]!=0x81) i+=32;
    CHECK(i<512 && root[i+1]==0 && get32(root+i+20)==2);
    CHECK(get32(root+i+24)==(count+7)/8 && !get32(root+i+28));
    for (int j=1; j>=0; --j) {
        unsigned char *p=boot[j];
        CHECK(!memcmp(p,b,106) && !memcmp(p+108,b+108,4));
        uint32_t sum=checksum(p);
        for (int k=5632;k<6144;k+=4) CHECK(get32(p+k)==sum);
        memcpy(p+72,&end,8);
        memcpy(p+84,&length,4);
        memcpy(p+92,&next,4);
        p[112]=0xff;
        sum=checksum(p);
        for (int k=5632;k<6144;k+=4) memcpy(p+k,&sum,4);
    }
    if (verify || old==end) return 0;
    // Newly exposed FAT and bitmap bytes are zero in the sparse image.
    uint64_t bytes=(next+7)/8;
    memcpy(root+i+24,&bytes,8);
    CHECK(pwrite(fd,root,sizeof root,offset)==sizeof root);
    for (int j=1;j>=0;--j)
        CHECK(pwrite(fd,boot[j],6144,j*6144)==6144);
    CHECK(fsync(fd)==0 && close(fd)==0);
    return 0;
}
