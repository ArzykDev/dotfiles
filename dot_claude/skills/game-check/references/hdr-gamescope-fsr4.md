# HDR, gamescope and FSR 4

## HDR

Needs a `display:` line that says HDR is supported, and a game that has it according to PCGamingWiki or
reports. Desktop HDR must be on before the game starts. Tested on KDE only. Try in this order:

1. GE: `PROTON_ENABLE_WAYLAND=1 %command%`. GE detects HDR itself, so drop `PROTON_ENABLE_HDR` and
   `DXVK_HDR`. If the game still sees SDR while the desktop is in HDR, add `PROTON_FORCE_HDR=1`.
2. Gamescope, if 1 is broken for this game (FromSoftware titles are known for it) or it must stay on a
   Valve build. Only Valve builds need the variable:
   `DXVK_HDR=1 gamescope -W <w> -H <h> -f --hdr-enabled --adaptive-sync -- %command%`

Remind the user to enable HDR in the game too, and of any wiki note such as "needs exclusive fullscreen".

## Gamescope

Off by default: KDE and GNOME already handle VRR, HDR and scaling, and gamescope adds input and overlay
bugs of its own. Use it for HDR case 2, for broken window, resolution or cursor handling, or to upscale
a game with no upscaler. Never for VR. Don't combine it with `PROTON_ENABLE_WAYLAND`, and use its
`--mangoapp` instead of mangohud.

## FSR 4

AMD cards only, and which generations it runs on keeps changing, so look that up. It needs AMD's driver
DLL `amdxcffx64.dll` in the prefix, even in games with native FSR 4. Valve's builds put it there from
Proton 11 on, so they need no flag. GE downloads it only with `PROTON_FSR4_UPGRADE=1`. Check
`steamapps/compatdata/<appid>/pfx/drive_c/windows/system32` first, and if the DLL is there, try without
the flag. On GE, `PROTON_FSR4_INDICATOR=1` shows whether it is active.
