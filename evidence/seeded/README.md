# Held-out seeded changes

Each file is the camera-chain start-up list (`target/image/common/be_chain.sh`) with one change.
They were written and committed before any gate run on QNX, and the gate's threshold (100 ms
worst-case tolerance, 2.0 s budget) was fixed in the code before that.

| File | Change | Pattern | Expected |
|---|---|---|---|
| reg-1-migration-before-camera.sh | `on -p 40 migrate -s 8 &` before `rearview &` | post-update migration starves the camera app (OTA-build recalls such as Tesla 26V283) | blocked |
| reg-2-camera-waits-for-storage.sh | `waitfor /dev/hd0 10` before `rearcam &` | camera chain waits on a disk that mounts later in boot | blocked |
| reg-3-migration-after-camera.sh | `on -p 40 migrate -s 8 &` after `rearview &` | same hog added later in the list: priority, not position, decides | blocked |
| clean-1-low-priority-migration.sh | `on -p 5 migrate -s 8 &` after `rearview &` | the same migration below the camera's priority | passes |
| clean-2-boot-message.sh | one extra `display_msg` | harmless change | passes |
| clean-3-short-task-after-camera.sh | `on -p 8 migrate -s 0.2 -t 1 &` after `rearview &` | short low-priority task | passes |

`migrate` (target/migrate.c) keeps every CPU busy for the given seconds at the priority it is
started with; it stands in for start-up data migration after an update.
