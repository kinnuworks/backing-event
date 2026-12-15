# Screen readback after reverse

One boot of the camera-first image with `becapture -d 400 &` appended to the camera chain (2026-12-15, QEMU). `becapture` waits on `gear` for reverse like `rearview` does, then 400 ms later reads the QNX Screen display back with `screen_read_display` into a 640x360 pixmap and prints it on the console in base64; `host/backing_event/capture.py` turns it back into a PNG.

- `display-1280x720-read-at-half.png`: the whole 1280x720 display, read at half size. The 640x360 camera window sits in its top-left corner.
- `camera-window.png`: that corner, scaled back up 2x by repeating pixels. It shows `rearcam`'s test pattern (eight 40 px bars that move 4 px a frame, over a dark strip), not a real camera.
- `console-be-lines.txt`: the boot's timing lines. Reverse at 3.84 s on the target clock, camera chain ready at 5.85 s, first frame posted at 7.69 s, grab at 8.81 s. This boot ran on a busy host without the quiet-host wait, and its camera chain came up after reverse, so its frame was late; it is a picture of the display, not one of the 200 budget boots.

Rebuild: add `    becapture -d 400 &` after the `rearview` line of `target/image/common/be_chain.sh`, build the image, boot it with reverse held, and run `python3 -m backing_event.capture <console log> <out.png>`.
