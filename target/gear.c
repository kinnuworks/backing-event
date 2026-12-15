/* gear: the transmission-range signal.
 *
 * Reads the gear line (a serial port the host drives; 'R' = reverse selected) and serves
 * BE_MSG_WAIT_REVERSE over QNX message passing. A client that sends it stays blocked until
 * reverse arrives, then gets the reverse time in the reply. Because the client is
 * reply-blocked on us, the kernel runs this server at the client's priority (priority
 * inheritance), so the camera chain's priority follows the request, not this process.
 *
 * usage: gear [-d /dev/ser2]
 */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include "be.h"

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static uint64_t reverse_ns;          /* 0 until reverse is selected */
static int waiting[16];
static int nwaiting;

static void reply_all(void) {
    be_reverse_reply_t r = { .reverse_ns = reverse_ns };
    for (int i = 0; i < nwaiting; i++) MsgReply(waiting[i], EOK, &r, sizeof r);
    nwaiting = 0;
}

static void *line_reader(void *arg) {
    const char *dev = arg;
    int fd = open(dev, O_RDONLY);
    if (fd < 0) { BE_LOG("fault gear cannot open %s: %s", dev, strerror(errno)); return NULL; }
    struct termios t;
    if (tcgetattr(fd, &t) == 0) { cfmakeraw(&t); tcsetattr(fd, TCSANOW, &t); }
    char c;
    while (read(fd, &c, 1) == 1) {
        if (c != 'R') continue;
        uint64_t now = be_now_ns();
        pthread_mutex_lock(&lock);
        if (reverse_ns == 0) {
            reverse_ns = now;
            BE_LOG("reverse %llu", (unsigned long long)now);
            reply_all();
        }
        pthread_mutex_unlock(&lock);
    }
    return NULL;
}

int main(int argc, char **argv) {
    const char *dev = "/dev/ser2";
    for (int i = 1; i < argc - 1; i++) if (!strcmp(argv[i], "-d")) dev = argv[i + 1];

    name_attach_t *att = name_attach(NULL, BE_GEAR_NAME, 0);
    if (!att) { BE_LOG("fault gear name_attach: %s", strerror(errno)); return 1; }
    pthread_t th;
    pthread_create(&th, NULL, line_reader, (void *)dev);

    for (;;) {
        union { be_msg_t m; struct _pulse p; struct _io_connect c; } msg;
        int rcvid = MsgReceive(att->chid, &msg, sizeof msg, NULL);
        if (rcvid == 0) {                       /* pulse: client went away etc. */
            if (msg.p.code == _PULSE_CODE_DISCONNECT) ConnectDetach(msg.p.scoid);
            continue;
        }
        if (rcvid < 0) continue;
        if (msg.c.type == _IO_CONNECT) { MsgReply(rcvid, EOK, NULL, 0); continue; }
        if (msg.m.type != BE_MSG_WAIT_REVERSE) { MsgError(rcvid, ENOSYS); continue; }
        pthread_mutex_lock(&lock);
        if (reverse_ns) {
            be_reverse_reply_t r = { .reverse_ns = reverse_ns };
            MsgReply(rcvid, EOK, &r, sizeof r);
        } else if (nwaiting < (int)(sizeof waiting / sizeof waiting[0])) {
            waiting[nwaiting++] = rcvid;        /* stays reply-blocked until 'R' */
        } else {
            MsgError(rcvid, EAGAIN);
        }
        pthread_mutex_unlock(&lock);
    }
}
