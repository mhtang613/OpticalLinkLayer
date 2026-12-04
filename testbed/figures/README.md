# Figures for the presentation and poster

Each figure comes as an SVG (scalable, for the poster) and a 2x PNG (for slides).

| File | Shows |
|---|---|
| `timeline_100ms` | One 100 ms cut traced by the link monitor: default NIC (V0) vs our NIC (V-all, MODE 0x4B: TX hold + LPM + 10 ms fast watchdog). Each is the run closest to its group's median link-up time. |
| `testbed` | Servers, VMs, U250 and BF3, cables, test traffic, build and JTAG path. |
| `architecture` | OpenNIC datapath on the U250, where the link monitor and TX gate sit, and the MODE variants. |

The per-variant stage breakdown is `../results/breakdown.html` (also published as an artifact).

Regenerate (from `testbed/`):
```
python3 scripts/make_figures.py
cd figures; C="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
for f in timeline_100ms:1400,650 testbed:1400,760 architecture:1400,860; do n=${f%%:*}; s=${f#*:}
  "$C" --headless=new --hide-scrollbars --force-device-scale-factor=2 --window-size=$s --screenshot=$PWD/$n.png file://$PWD/$n.svg; done
```
