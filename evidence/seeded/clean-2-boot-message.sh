# The camera chain, in the order it must come up. Shared by both image variants; each variant
# decides where in the boot it runs. Lines are IFS start-up script commands (mkifs syntax).
    display_msg "BE chain-start"
    display_msg "BE build 2026.12.15"
    __BE_GEAR_DEVC__
    waitfor /dev/ser2 2
    gear -d /dev/ser2 &
    waitfor /dev/name/local/be-gear 2
    screen -c /proc/boot/graphics.conf &
    waitfor /dev/screen 5
    rearcam &
    waitfor /dev/name/local/be-rearcam 2
    rearview &
