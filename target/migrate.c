/* migrate: a stand-in for post-update data migration, the kind of start-up work that recall
 * reports describe running after an OTA build. It keeps every CPU busy for a set time at the
 * priority it was started with (use `on -p <prio> migrate ...`).
 *
 * usage: migrate [-s seconds] [-t threads]   (default 8 s, one thread per CPU)
 * Logs "BE migrate start/end" so the boot log shows when it ran.
 */
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syspage.h>
#include "be.h"

static uint64_t until_ns;

static void *spin(void *arg) {
    (void)arg;
    volatile uint64_t x = 0;
    while (be_now_ns() < until_ns) x++;
    return NULL;
}

int main(int argc, char **argv) {
    double secs = 8.0;
    int threads = _syspage_ptr->num_cpu;
    for (int i = 1; i < argc - 1; i++) {
        if (!strcmp(argv[i], "-s")) secs = atof(argv[i + 1]);
        else if (!strcmp(argv[i], "-t")) threads = atoi(argv[i + 1]);
    }
    if (threads < 1) threads = 1;
    if (threads > 64) threads = 64;
    until_ns = be_now_ns() + (uint64_t)(secs * 1e9);
    BE_LOG("migrate start %llu threads %d", (unsigned long long)be_now_ns(), threads);
    pthread_t t[64];
    for (int i = 1; i < threads; i++) pthread_create(&t[i], NULL, spin, NULL);
    spin(NULL);
    for (int i = 1; i < threads; i++) pthread_join(t[i], NULL);
    BE_LOG("migrate end %llu", (unsigned long long)be_now_ns());
    return 0;
}
