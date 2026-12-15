/* rearcam: the rear camera.
 *
 * Fills a shared-memory ring with frames at a fixed rate, as a camera driver would, and
 * answers BE_MSG_LATEST_FRAME with the newest slot. Frames come from a raw RGBX clip file
 * (BE_W x BE_H, 4 bytes a pixel, frames back to back) when one is given; without one it
 * draws a labelled test pattern, so a missing clip is visible on screen, never hidden.
 *
 * usage: rearcam [-f clip.rgbx] [-r fps]
 */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/dispatch.h>
#include <sys/mman.h>
#include <sys/neutrino.h>
#include "be.h"

static be_ring_t *ring;
static volatile uint32_t latest_seq;
static volatile int latest_slot = -1;
static const uint8_t *clip;
static size_t clip_frames;
static int fps = 30;

static void pattern(uint32_t *px, uint32_t seq) {
    for (int y = 0; y < BE_H; y++)
        for (int x = 0; x < BE_W; x++) {
            uint32_t band = (uint32_t)((x + seq * 4) / 40) & 7;
            static const uint32_t col[8] = { 0xffffff, 0xffff00, 0x00ffff, 0x00ff00,
                                             0xff00ff, 0xff0000, 0x0000ff, 0x202020 };
            px[y * BE_W + x] = (y > BE_H - 40) ? 0x101010 : col[band];
        }
}

static void *capture(void *arg) {
    (void)arg;
    const uint64_t period = 1000000000ull / (uint64_t)fps;
    uint64_t next = be_now_ns();
    for (uint32_t seq = 1;; seq++) {
        int slot = (int)(seq % BE_RING);
        if (clip) memcpy(ring->pixels[slot], clip + (size_t)((seq - 1) % clip_frames) * BE_W * BE_H * 4, BE_W * BE_H * 4);
        else pattern(ring->pixels[slot], seq);
        ring->captured_ns[slot] = be_now_ns();
        ring->seq[slot] = seq;
        latest_slot = slot;
        latest_seq = seq;
        if (seq == 1) BE_LOG("camera-ready %llu", (unsigned long long)ring->captured_ns[slot]);
        next += period;
        uint64_t now = be_now_ns();
        if (next > now) {
            struct timespec ts = { (time_t)((next - now) / 1000000000ull), (long)((next - now) % 1000000000ull) };
            nanosleep(&ts, NULL);
        }
    }
    return NULL;
}

static void load_clip(const char *path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) { BE_LOG("fault rearcam no clip %s, using test pattern", path); return; }
    off_t size = lseek(fd, 0, SEEK_END);
    size_t frame = (size_t)BE_W * BE_H * 4;
    if (size < (off_t)frame) { BE_LOG("fault rearcam clip too short"); close(fd); return; }
    void *p = mmap(NULL, (size_t)size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED) { BE_LOG("fault rearcam mmap clip: %s", strerror(errno)); return; }
    clip = p;
    clip_frames = (size_t)size / frame;
}

int main(int argc, char **argv) {
    for (int i = 1; i < argc - 1; i++) {
        if (!strcmp(argv[i], "-f")) load_clip(argv[i + 1]);
        if (!strcmp(argv[i], "-r")) fps = atoi(argv[i + 1]) > 0 ? atoi(argv[i + 1]) : 30;
    }
    int fd = shm_open(BE_CAM_SHM, O_RDWR | O_CREAT, 0644);
    if (fd < 0 || ftruncate(fd, sizeof(be_ring_t)) != 0) { BE_LOG("fault rearcam shm: %s", strerror(errno)); return 1; }
    ring = mmap(NULL, sizeof(be_ring_t), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (ring == MAP_FAILED) { BE_LOG("fault rearcam mmap: %s", strerror(errno)); return 1; }

    name_attach_t *att = name_attach(NULL, BE_CAM_NAME, 0);
    if (!att) { BE_LOG("fault rearcam name_attach: %s", strerror(errno)); return 1; }
    pthread_t th;
    pthread_create(&th, NULL, capture, NULL);

    for (;;) {
        union { be_msg_t m; struct _pulse p; struct _io_connect c; } msg;
        int rcvid = MsgReceive(att->chid, &msg, sizeof msg, NULL);
        if (rcvid == 0) { if (msg.p.code == _PULSE_CODE_DISCONNECT) ConnectDetach(msg.p.scoid); continue; }
        if (rcvid < 0) continue;
        if (msg.c.type == _IO_CONNECT) { MsgReply(rcvid, EOK, NULL, 0); continue; }
        if (msg.m.type != BE_MSG_LATEST_FRAME) { MsgError(rcvid, ENOSYS); continue; }
        int slot = latest_slot;
        if (slot < 0) { MsgError(rcvid, EAGAIN); continue; }
        be_frame_reply_t r = { .slot = slot, .seq = ring->seq[slot], .captured_ns = ring->captured_ns[slot] };
        MsgReply(rcvid, EOK, &r, sizeof r);
    }
}
