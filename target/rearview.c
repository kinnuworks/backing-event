/* rearview: the rear-view display.
 *
 * Sets up its Screen window before reverse, then blocks on the gear service. When reverse
 * arrives it asks the camera for the newest frame, copies it into the window buffer, posts
 * it, and stamps "BE frame <ns> <seq>" once the post has been flushed to Screen.
 *
 * usage: rearview [-n frames]   (frames to show after reverse; default 90)
 */
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <screen/screen.h>
#include <sys/dispatch.h>
#include <sys/mman.h>
#include <sys/neutrino.h>
#include "be.h"

static int open_service(const char *name) {
    for (int tries = 0; tries < 2000; tries++) {           /* up to ~10 s while the boot comes up */
        int coid = name_open(name, 0);
        if (coid >= 0) return coid;
        usleep(5000);
    }
    BE_LOG("fault rearview cannot reach %s", name);
    exit(1);
}

int main(int argc, char **argv) {
    int frames = 90;
    for (int i = 1; i < argc - 1; i++) if (!strcmp(argv[i], "-n")) frames = atoi(argv[i + 1]);

    screen_context_t ctx;
    screen_window_t win;
    if (screen_create_context(&ctx, SCREEN_APPLICATION_CONTEXT) != 0) { BE_LOG("fault rearview screen context: %s", strerror(errno)); return 1; }
    if (screen_create_window(&win, ctx) != 0) { BE_LOG("fault rearview screen window: %s", strerror(errno)); return 1; }
    int usage = SCREEN_USAGE_WRITE | SCREEN_USAGE_NATIVE;
    int format = SCREEN_FORMAT_RGBX8888;
    int size[2] = { BE_W, BE_H };
    screen_set_window_property_iv(win, SCREEN_PROPERTY_USAGE, &usage);
    screen_set_window_property_iv(win, SCREEN_PROPERTY_FORMAT, &format);
    screen_set_window_property_iv(win, SCREEN_PROPERTY_BUFFER_SIZE, size);
    if (screen_create_window_buffers(win, 2) != 0) { BE_LOG("fault rearview buffers: %s", strerror(errno)); return 1; }
    screen_buffer_t bufs[2];
    screen_get_window_property_pv(win, SCREEN_PROPERTY_RENDER_BUFFERS, (void **)bufs);
    uint8_t *ptr[2];
    int stride[2];
    for (int i = 0; i < 2; i++) {
        screen_get_buffer_property_pv(bufs[i], SCREEN_PROPERTY_POINTER, (void **)&ptr[i]);
        screen_get_buffer_property_iv(bufs[i], SCREEN_PROPERTY_STRIDE, &stride[i]);
    }

    int cam_fd = -1;
    for (int tries = 0; tries < 2000 && cam_fd < 0; tries++) { cam_fd = shm_open(BE_CAM_SHM, O_RDONLY, 0); if (cam_fd < 0) usleep(5000); }
    if (cam_fd < 0) { BE_LOG("fault rearview no camera ring"); return 1; }
    const be_ring_t *ring = mmap(NULL, sizeof(be_ring_t), PROT_READ, MAP_SHARED, cam_fd, 0);
    close(cam_fd);
    if (ring == MAP_FAILED) { BE_LOG("fault rearview mmap ring: %s", strerror(errno)); return 1; }

    int gear = open_service(BE_GEAR_NAME);
    int cam = open_service(BE_CAM_NAME);
    BE_LOG("rearview-armed %llu", (unsigned long long)be_now_ns());

    be_msg_t wait = { .type = BE_MSG_WAIT_REVERSE };
    be_reverse_reply_t rev;
    if (MsgSend(gear, &wait, sizeof wait, &rev, sizeof rev) != 0) { BE_LOG("fault rearview gear: %s", strerror(errno)); return 1; }

    for (int n = 0; n < frames; n++) {
        be_msg_t ask = { .type = BE_MSG_LATEST_FRAME };
        be_frame_reply_t fr;
        while (MsgSend(cam, &ask, sizeof ask, &fr, sizeof fr) != 0) usleep(1000);
        int b = n & 1;
        const uint32_t *src = ring->pixels[fr.slot];
        for (int y = 0; y < BE_H; y++) memcpy(ptr[b] + (size_t)y * stride[b], src + (size_t)y * BE_W, BE_W * 4);
        int rect[4] = { 0, 0, BE_W, BE_H };
        screen_post_window(win, bufs[b], 1, rect, 0);
        screen_flush_context(ctx, SCREEN_WAIT_IDLE);
        if (n == 0) BE_LOG("frame %llu %u", (unsigned long long)be_now_ns(), fr.seq);
        usleep(33000);
    }
    for (;;) pause();
}
