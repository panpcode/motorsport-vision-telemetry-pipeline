# motorsport-vision-telemetry-pipeline

[![tests](https://github.com/panpcode/motorsport-vision-telemetry-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/panpcode/motorsport-vision-telemetry-pipeline/actions/workflows/tests.yml)

**The onboard camera as one more sensor.** From the image alone it measures speed, yaw rate and the track limits, puts every frame on the same timeline as the car's telemetry, and shows where a lap is won or lost.

![Eau Rouge to Raidillon at 270-285 km/h: tarmac and track limits found from the image, speed and yaw from the video next to the game's true values](docs/images/forza_eau_rouge.webp)

![Six moments at Spa: tarmac (green) and track limits (cyan) found from the image; speed and yaw from the video next to the game's true values](docs/images/forza_track_limits_spa.jpg)

## What it is for

Rally and endurance teams log hundreds of car channels, but onboard video is mostly watched, not measured. This project treats the camera as one more sensor:

- **Video as data.** From the image alone: speed, yaw rate, the track limits and the car's position between them, objects ahead and how far away they are. Useful where sensors are missing or need a cross-check: a camera-only test, a recce car, an onboard without telemetry.
- **One timeline.** Video and telemetry are aligned to the millisecond, so every frame can be read next to what the car was doing at that moment, live or after the run.
- **Where the time goes.** Two laps compared by distance: the gap at every metre, the time won or lost in each corner, and why (braking point, minimum speed, when full throttle comes back).

## What it achieved so far

Measured on a 17 min session at Spa-Francorchamps (Forza Motorsport on Xbox, 7 laps in the #8 Toyota TS040 Hybrid), with the game's own 60 Hz telemetry as the ground truth:

| From the video alone | Mean error | Correlation with the game |
|---|---|---|
| Speed, learned model (laps it never saw) | 10.1 km/h, at 195 km/h on average | 0.984 |
| Yaw rate, optical flow | 3.0 °/s | 0.96 |
| Video start vs telemetry | found automatically: +890 ms | 0.97 |

- **Braking points from the video alone:** 20 of 21 found on laps the model never saw, median 10 m from where the brake pedal really went down, no false alarms.
- **Track limits** from the colour of the tarmac, through corners and next to the kerbs.
- **Speed learned from the game's telemetry**, with no hand labelling. When the car stopped for 5 s where it is normally flat out, the model went to 0 with it: it reads motion, not the track.
- **Lap comparison** corner by corner, on real F1 data (checked against official sector times: mean error 0.03 s) and on the Spa laps.
- **Streaming on a laptop:** from camera frame to database in about 45 ms (p50), through Kafka, a Go ingester and ClickHouse, into Grafana.
- **Real data found real bugs:** a Wi-Fi stall that shifted 2 s of telemetry, OBS repeating 4,346 frames. Both fixed, both covered by tests.

## What you get

- The whole stack on a laptop with one command (`make up`): Kafka-compatible broker, ClickHouse, Grafana dashboards. No cloud account.
- Live replay of a recorded run through the full streaming path.
- Accuracy measured against real ground truth (game telemetry, official F1 sector times), with the weak spots stated.
- The same analysis on real F1 data (OpenF1) and on your own laps from a racing game (Forza Motorsport on Xbox).

```
camera frames  ─► cv-ai-worker (YOLOv8 + OpenCV + speed model) ─► Redpanda ─► ingester (Go) ─► ClickHouse ─► Grafana
car telemetry  ─► telemetry-producer ──────────────────────────────┘
```

## Quick start

```bash
make setup      # Python venv + deps
make up         # infra containers
make laps       # real F1 laps compared: VER vs NOR, Abu Dhabi 2025 quali
make test       # unit tests (also run on every push by GitHub Actions)
```

Your own session from Forza Motorsport: see [below](#own-data-forza-motorsport-on-xbox). The first test used a public road-car dataset with real GPS/IMU: [docs/kitti.md](docs/kitti.md).

## How video and telemetry stay in sync

Both streams carry their recorded timestamps. On replay, both services map them onto the same wall clock (`ts = start + (recorded − t0)`), with the same `run_id`, `start` and `t0` passed by `make forza-demo` (or `make demo`). The Go ingester writes both to ClickHouse, and the view `motorsport.frames_with_telemetry` joins each frame to its nearest telemetry sample, before or after it (two `ASOF JOIN`s), so it works for any sample rate (10 Hz GPS, 60 Hz game telemetry). Frames with no sample within 200 ms are left out. After a schema change, `make migrate` applies it to a running ClickHouse.

Latency per step, measured on a live replay: [docs/kitti.md](docs/kitti.md#latency-live-replay-make-demo).

## Lap comparison: where time is won

`make laps` takes two real laps and finds where one driver gains on the other, corner by corner:

![Lap comparison: VER vs NOR, Abu Dhabi 2025 qualifying](docs/images/lap_comparison_yas_marina.png)

```
make laps A=VER B=NOR EVENT="Yas Marina" YEAR=2025 SESSION=Qualifying

VER 1:22.207  vs  NOR 1:22.408  (gap +0.201 s, track 5223 m)
Delta checked against official sector times: max error 0.036 s, corrected

C3  @ 2630 m  NOR loses 0.121 s  -  VER: brakes 15 m later
C4  @ 3675 m  VER loses 0.047 s  -  NOR: full throttle 60 m earlier
...
```

How it works:

1. **Distance, not time.** Speed is integrated into distance, so both laps can be compared at the same point on track. The gap at each metre is the time difference there.
2. **Corners** are the clear speed dips. A chicane with no real straight between its two dips counts as one corner.
3. **Time per corner** is measured from the straight before to the straight after. This is where the gap line is most reliable.
4. **Why**: braking point, minimum speed, where full throttle comes back, top speed after. Only differences above the data resolution are reported (15 m, 3 km/h).
5. **Check against official timing.** The distance from integrated speed drifts a few metres, so the gap is compared with the official F1 sector times. Measured error over 6 laps: mean 0.03 s, max 0.10 s. The gap is then corrected to match them.

The output goes to `output/laps_*.png` and to the Grafana dashboard **Lap Comparison**. That dashboard shows the gap, speed, throttle and brake by distance, a track map of who is faster every 200 m, and the corner table.

The analysis only needs time, speed, throttle, brake and x/y per sample, so the same code works on game telemetry.

Data: [OpenF1](https://openf1.org) (free historical data, no account). FastF1 needs a paid F1 TV login since 2026. Samples come about 4 times a second, so braking points are ±15 m. The gap line can swing inside slow corners, but the corner totals stay reliable.

## Own data: Forza Motorsport on Xbox

Video and telemetry from the same drive, with true values for everything the CV worker estimates (speed, yaw rate, slip angle) at 60 Hz.

```
Xbox ─HDMI─► Elgato capture card ─USB─► Mac: OBS records the video (1080p60, bumper camera)
Xbox ─"Data Out" UDP (Wi-Fi/LAN)─────► Mac: record_udp_telemetry.py stores raw packets + PC clock time
```

In the game: Settings → Gameplay & HUD → Data Out **On**, IP = the Mac's address, port `5300`. Then:

```bash
python3 scripts/record_udp_telemetry.py --port 5300   # while driving; OBS records at the same time
# put telemetry_*.csv and the OBS .mp4 in one folder, e.g. sample-data/forza/monza
make forza-decode FORZA=sample-data/forza/monza   # raw packets -> telemetry.csv, lap times
make forza-laps   FORZA=...   # fastest vs second fastest lap, corner by corner (Grafana: Lap Comparison)
make forza-cv     FORZA=...   # CV on the video
make forza-sync   FORZA=...   # exact video offset + camera FOV/height -> sync.json
make forza-cv     FORZA=...   # again, now calibrated
make forza-sync   FORZA=...   # final accuracy: video vs game
make forza-speed  FORZA=...   # optional: learn speed from the video, labelled by the game (then forza-cv again)
make forza-demo   FORZA=...   # live replay through Kafka -> ClickHouse -> Grafana
```

How it works:

- **Store raw, decode later.** Packets are saved as they arrive. `decode_forza.py` reads them (Forza Motorsport 2023 and 7 layouts) into one CSV with the project's units and signs. Wi-Fi delays packets by a few ms, sometimes 50+, so each sample uses the game's own clock, shifted to the PC clock by the smallest delay seen in each 2 s window.
- **Video start.** OBS names the file by its start time, to the second. The capture card and OBS add a delay on top. `sync_video.py` finds the exact offset by matching the yaw rate seen in the video to the game's yaw rate (cross-correlation). Before matching, the game signal gets the same smoothing and frame timing as the CV worker, so the worker's own lag cancels out.
- **Camera calibration.** Video yaw scales with focal length, video speed with focal length × camera height. Fitting both against the game gives the camera's real FOV and height, without a calibration target.
- **Lap comparison** uses the same code as F1. The lap time comes from the game, and the integrated distance is checked against the game's odometer.

Tested on synthetic packets and video estimates with a known offset and camera: the offset, FOV and height came back exact.

The recording itself isn't in the repo (900 MB of video); record your own with the steps above.

### First session: Spa-Francorchamps

Recorded on an Xbox Series X: 7 laps in the #8 Toyota TS040 Hybrid (the 2014 WEC champion car), 17 min of 1080p60 video and 63,939 telemetry packets (all received, 60 Hz).

![Onboard frame from the recording: Eau Rouge, lap 7](docs/images/forza_onboard_spa.jpg)

```
make forza-decode FORZA=output/forza/spa

packets: {331: 63939}  ->  58750 on track, 981 s, 60 Hz
  lap 5: 2:11.412
  lap 6: 2:08.796
  lap 7: 2:08.429
steer vs yaw correlation +0.77
```

The fastest two laps in Grafana (**Lap Comparison**). Lap 7 is 0.37 s faster: it gains most out of La Source (C1) and down the Kemmel straight, and loses 0.89 s in C4, where lap 6 carried 25 km/h more through the slowest point.

![Lap Comparison dashboard: lap 7 vs lap 6 at Spa](docs/images/forza_lap_comparison_spa.png)

What the real data showed:

- The integrated distance is within 0.5 % of the game's odometer (6969 m vs 7002 m).
- Wi-Fi once held back every packet for about 2 s. The clock alignment now also looks at the neighbour windows, so a stall like this no longer shifts the samples (covered by a unit test).

### Computer vision on the Spa video

The CV worker ran on the whole 17 min recording, with the game HUD, the rear-view mirror and the car's own bodywork masked out (`--mask`, darkened in the image at the top). `make forza-sync` then lined it up with the game: the video starts 890 ms after the time in the OBS file name, and the camera's field of view came out at 83.8°.

Video vs game, 29,417 frames on track:

| Signal | Mean abs error | Correlation | Note |
|---|---|---|---|
| Yaw rate | 3.0 °/s (true mean 13.3 °/s) | 0.96 | Works. Lap 7 alone: 2.65 °/s, 0.98 |
| Speed, from flow + camera height | — | ~0 | Doesn't work here, see below |
| Speed, learned model | 10.1 km/h (true mean 195 km/h) | 0.984 | Laps 6–7, never seen in training. See below |
| Slip angle | — | ~0 | The TS040 barely slides (true mean 2.2°), below what the video can see |

![Yaw rate from the video vs the game over lap 7](docs/images/forza_yaw_video_vs_game.png)

Why speed from flow fails here and not on the [KITTI road car](docs/kitti.md): speed comes from how fast road points move down the image. There the camera is 1.65 m high at about 40 km/h. Here it is about 0.5 m above the road at 200+ km/h: the road close to the car moves around 200 pixels between frames and is blurred by the game's motion blur, and the road further away is plain grey with nothing to track. Dense flow, full resolution and only the band just below the horizon were also tried; none got the correlation above 0.13.

**Track limits.** Edges as straight lines (Canny + Hough) work on a road but not here: the track bends all the time, and the kerbs and run-off have strong edges of their own. So on circuits the worker finds the tarmac by colour (`--road surface`): asphalt is grey, kerbs, run-off and grass are coloured. The grey patch in front of the car is the track, and its outline is the track limits, also through corners. Weak spots: a grey concrete wall next to the track can be taken as tarmac, and a deep tree shadow on the track can be left out of it. The outline is smoothed over frames, so one bad frame doesn't make it jump.

### Learning speed from the game's telemetry

Every frame of the recording comes with the true speed from the game, so speed can be learned instead of computed: 28,086 labelled samples, with nobody labelling anything by hand.

- **Input: motion only.** The model sees the optical flow between two consecutive frames (dx, dy, 128x72), not the picture, so it can't simply learn "this corner = 120 km/h". The masked areas are zeroed, or it could read the speedometer.
- **Model:** a small CNN (4 conv layers, 0.84 M weights), trained on the Mac GPU in a few minutes.
- **Split by lap:** laps 1–4 train, lap 5 picks the best epoch, laps 6–7 are the test.
- **Did it learn motion or the track?** Baseline "position memory": the speed the car had at the same spot in the training laps, which is what memorising the track could reach. On a second run, lap 2 is held out instead: the lap where the car stopped for 5 s before the line, where it is normally at full speed.

| Test laps | Learned model | Position memory | Constant (mean) |
|---|---|---|---|
| 6–7 | 10.1 km/h, corr 0.984 | 9.4 km/h, corr 0.972 | 61.9 km/h |
| 2, with the stop | **9.3 km/h, corr 0.987** | 17.3 km/h, corr 0.872 | 67.7 km/h |

On normal laps, knowing the spot on track is about as good, because a consistent driver is at the same speed at the same place. On the lap with the stop, the model drops to 0 with the car, while position memory stays at 167 km/h:

![Speed from the video on a lap the model never saw, including a stop](docs/images/forza_speed_model_lap2.png)

The data had its own catch: OBS wrote 4,346 frames twice when it fell behind. Between two identical frames there is no motion, so the model read "stopped" at 250 km/h. Repeated frames are now skipped and the motion is divided by the real time between frames, in training and in the CV worker. A longer run of identical frames (3+) is a car that really stopped.

Limits: one track, one car, one camera, 17 minutes. Whether it works on another track without retraining is the next thing to record. `make forza-speed` rebuilds the dataset and the model; `make forza-cv` then uses `speed_model.pt` if it is in the session folder.

### Braking points from the video

Speed alone is enough to find where the driver brakes: a fall of 40 km/h or more within 0.7 s. Noise on the straights doesn't do that, and a new braking point counts only after the car has accelerated again. The truth is where the brake pedal went down in the telemetry. Checked on the 3 laps the model never saw (2, 6, 7), counting the real braking zones (speed falls by 60+ km/h):

| Braking points | Found from video | Missed | False alarms | Median error | Within 25 m |
|---|---|---|---|---|---|
| 21 | 20 | 1 | 0 | 10 m | 17 |

10 m is about 0.15 s at 250 km/h. Light braking (15–50 km/h off before a fast corner) isn't caught with this rule.

![Braking points found from the video vs the brake pedal, on a lap the model never saw](docs/images/forza_braking_points_spa.png)

Honest notes: the rule's settings were picked on these same laps (nearby settings give 10–15 m, so it isn't a lucky setting). The position along the track comes from the telemetry here; for a rival's onboard it would have to come from the video too. `make forza-brakes` runs it.

UIs: Grafana http://localhost:3000 (Vision + Telemetry and Lap Comparison dashboards, no login) · Redpanda Console http://localhost:8080

Run `make forza-demo` and watch the dashboard update live (pick the newest run in the *Run* dropdown).

> The CV worker runs natively, not in Docker, so it can use the Apple Silicon GPU (MPS).

## What the CV worker measures

| Field | How |
|---|---|
| `detections`, `n_hazards` | YOLOv8 (cars, people, animals). Distance from pinhole model: `f · real_height / box_height`. Hazard = within 60 m and on the road |
| `lateral_offset` | Position between the road edges or track limits: -1 = left, 0 = centre, +1 = right. Edges as straight lines (Canny + Hough), or the tarmac by colour on circuits (`--road surface`) |
| `apex_dist` | Distance to the inside edge while cornering (0 = on the apex) |
| `yaw_rate_deg_s` | Sideways optical flow of far points |
| `slip_angle_deg` | Angle between camera heading and the focus of expansion (true travel direction) |
| `speed_est_kmh` | Ground-point flow + camera height (flat road assumption), or a model learned from game telemetry (`--speed-model`) |

## Benchmarks

Measured by the worker itself (`make forza-cv` prints p50/p95). Only real numbers go here.

| Machine | Input | YOLO p50 | Pipeline FPS |
|---|---|---|---|
| Apple Silicon (MPS), yolov8n | Forza 1920x1080, every 2nd frame, speed model, annotated video | 18.5 ms | ~23 |

## About

I'm Panos, a software engineer who loves motorsport, and this project is where the two meet.

With two small kids, I don't have much free time these days. AI tools have made it possible to build something like this quickly in the time I do have. I really enjoy working on apps like this, playing with them and improving them bit by bit.

If you'd like to add something, whether you write code or not, feel free to open an issue or a pull request for anything you want. Cheers!
