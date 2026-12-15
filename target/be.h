/* Shared definitions for the Backing Event target programs (QNX 8.0). */
#ifndef BACKING_EVENT_H
#define BACKING_EVENT_H

#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <sys/iomsg.h>

#define BE_GEAR_NAME   "be-gear"     /* name_attach() name of the gear service */
#define BE_CAM_NAME    "be-rearcam"  /* name_attach() name of the camera service */
#define BE_CAM_SHM     "/be-rearcam" /* shared-memory frame ring */

#define BE_W 640
#define BE_H 360
#define BE_RING 4

/* Message types sit above _IO_MAX so they can't be mistaken for I/O messages. */
enum { BE_MSG_WAIT_REVERSE = _IO_MAX + 1, BE_MSG_LATEST_FRAME };

typedef struct { uint16_t type; uint16_t subtype; } be_msg_t;
typedef struct { uint64_t reverse_ns; } be_reverse_reply_t;
typedef struct { int32_t slot; uint32_t seq; uint64_t captured_ns; } be_frame_reply_t;

typedef struct {
    volatile uint32_t seq[BE_RING];
    volatile uint64_t captured_ns[BE_RING];
    uint32_t pixels[BE_RING][BE_W * BE_H]; /* RGBX8888 */
} be_ring_t;

/* One clock for every stamp: CLOCK_MONOTONIC, nanoseconds since boot. */
static inline uint64_t be_now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

/* Timing lines go to the console the host harness reads (see host/backing_event/results.py). */
#define BE_LOG(fmt, ...) do { fprintf(stdout, "BE " fmt "\n", ##__VA_ARGS__); fflush(stdout); } while (0)

#endif
