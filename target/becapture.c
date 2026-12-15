/* becapture: grabs what Screen is showing, for the record. Not part of the timed chain.
 *
 * Waits on the gear service like rearview does, then, after a short delay, reads the whole
 * composed display through a display-manager Screen context (screen_read_display), scaled
 * into a 640x360 pixmap, and prints it on the console as a binary PPM in base64:
 *   BEIMG begin <width> <height> <ns of the grab>
 *   BEIMG <base64 line>...
 *   BEIMG end
 * host/backing_event/capture.py turns those lines back into an image file.
 *
 * usage: becapture [-d ms]   (delay after reverse before the grab; default 300)
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <screen/screen.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include "be.h"

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static void emit(const uint8_t *data, size_t len) {
    char line[80];
    size_t i = 0;
    while (i < len) {
        int k = 0;
        for (int g = 0; g < 19 && i < len; g++) {          /* 19 groups of 3 bytes = 76 chars */
            uint32_t v = (uint32_t)data[i] << 16;
            int have = 1;
            if (i + 1 < len) { v |= (uint32_t)data[i + 1] << 8; have++; }
            if (i + 2 < len) { v |= data[i + 2]; have++; }
            i += have;
            line[k++] = B64[(v >> 18) & 63];
            line[k++] = B64[(v >> 12) & 63];
            line[k++] = have > 1 ? B64[(v >> 6) & 63] : '=';
            line[k++] = have > 2 ? B64[v & 63] : '=';
        }
        line[k] = 0;
        printf("BEIMG %s\n", line);
    }
}

int main(int argc, char **argv) {
    int delay_ms = 300;
    for (int i = 1; i < argc - 1; i++) if (!strcmp(argv[i], "-d")) delay_ms = atoi(argv[i + 1]);

    int gear = -1;
    for (int tries = 0; tries < 2000 && gear < 0; tries++) { gear = name_open(BE_GEAR_NAME, 0); if (gear < 0) usleep(5000); }
    if (gear < 0) { BE_LOG("fault becapture cannot reach %s", BE_GEAR_NAME); return 1; }
    be_msg_t wait = { .type = BE_MSG_WAIT_REVERSE };
    be_reverse_reply_t rev;
    if (MsgSend(gear, &wait, sizeof wait, &rev, sizeof rev) != 0) { BE_LOG("fault becapture gear: %s", strerror(errno)); return 1; }
    usleep((useconds_t)delay_ms * 1000);

    screen_context_t ctx;
    if (screen_create_context(&ctx, SCREEN_DISPLAY_MANAGER_CONTEXT) != 0) { BE_LOG("fault becapture context: %s", strerror(errno)); return 1; }
    int ndisp = 0;
    screen_get_context_property_iv(ctx, SCREEN_PROPERTY_DISPLAY_COUNT, &ndisp);
    if (ndisp < 1) { BE_LOG("fault becapture no display"); return 1; }
    screen_display_t disp[ndisp];
    screen_get_context_property_pv(ctx, SCREEN_PROPERTY_DISPLAYS, (void **)disp);

    screen_pixmap_t pix;
    if (screen_create_pixmap(&pix, ctx) != 0) { BE_LOG("fault becapture pixmap: %s", strerror(errno)); return 1; }
    int usage = SCREEN_USAGE_READ | SCREEN_USAGE_NATIVE;
    int format = SCREEN_FORMAT_RGBA8888;
    int size[2] = { BE_W, BE_H };
    screen_set_pixmap_property_iv(pix, SCREEN_PROPERTY_USAGE, &usage);
    screen_set_pixmap_property_iv(pix, SCREEN_PROPERTY_FORMAT, &format);
    screen_set_pixmap_property_iv(pix, SCREEN_PROPERTY_BUFFER_SIZE, size);
    if (screen_create_pixmap_buffer(pix) != 0) { BE_LOG("fault becapture pixmap buffer: %s", strerror(errno)); return 1; }
    screen_buffer_t buf;
    screen_get_pixmap_property_pv(pix, SCREEN_PROPERTY_RENDER_BUFFERS, (void **)&buf);
    if (screen_read_display(disp[0], buf, 0, NULL, 0) != 0) { BE_LOG("fault becapture read display: %s", strerror(errno)); return 1; }
    uint64_t grabbed = be_now_ns();

    uint8_t *px;
    int stride;
    screen_get_buffer_property_pv(buf, SCREEN_PROPERTY_POINTER, (void **)&px);
    screen_get_buffer_property_iv(buf, SCREEN_PROPERTY_STRIDE, &stride);

    char head[32];
    int hl = snprintf(head, sizeof head, "P6\n%d %d\n255\n", BE_W, BE_H);
    size_t len = (size_t)hl + (size_t)BE_W * BE_H * 3;
    uint8_t *ppm = malloc(len);
    if (!ppm) { BE_LOG("fault becapture out of memory"); return 1; }
    memcpy(ppm, head, (size_t)hl);
    uint8_t *o = ppm + hl;
    for (int y = 0; y < BE_H; y++) {
        const uint8_t *row = px + (size_t)y * stride;
        for (int x = 0; x < BE_W; x++) {           /* RGBA8888 is stored B,G,R,A in memory */
            *o++ = row[x * 4 + 2];
            *o++ = row[x * 4 + 1];
            *o++ = row[x * 4 + 0];
        }
    }
    printf("BEIMG begin %d %d %llu\n", BE_W, BE_H, (unsigned long long)grabbed);
    emit(ppm, len);
    printf("BEIMG end\n");
    fflush(stdout);
    return 0;
}
