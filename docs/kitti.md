# KITTI sample: real road car, real GPS/IMU

The first test of the pipeline, before the Forza recordings: a public driving dataset with a front camera and GPS/IMU recorded together, so the CV estimates can be checked against real sensors, and the whole streaming path can be replayed live.

## Data

The sample is a **KITTI raw** drive: front camera frames plus GPS/IMU (speed, yaw rate, position) with timestamps for every frame. `make sample` fetches only those files from the archive, not the full 1.2 GB.

> KITTI raw data © Geiger, Lenz, Stiller, Urtasun — *Vision meets Robotics: The KITTI Dataset*, IJRR 2013. Licensed [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/). The data is not included in this repo; the annotated frame below is shared under the same license.

```bash
make sample     # KITTI drive: front camera + GPS/IMU (~250 MB)
make cv         # -> output/annotated.mp4 + output/events.jsonl
make compare    # CV estimates vs real GPS/IMU
make demo       # live replay: telemetry + CV events to Redpanda (SHOW=1 for preview)
```

![CV worker on a KITTI frame: on-road hazards in red, road area, live estimates](images/cv_worker_kitti.png)

## Accuracy (vs KITTI GPS/IMU)

KITTI drive `2011_09_26_drive_0015`, 297 frames, `make compare`:

| Signal | Mean abs error | Correlation | Note |
|---|---|---|---|
| Speed | 5.1 km/h (true mean 42 km/h) | 0.87 | Flow + camera height (1.65 m) |
| Yaw rate | 1.4 °/s | 0.20 | Mostly straight drive (true yaw within ±1.4 °/s), so this is mostly noise. The Forza session has the corners: 0.96 there |

## Latency, live replay (`make demo`)

| Step | Latency |
|---|---|
| Frame ↔ telemetry sample (sync gap) | 1–13 ms |
| Telemetry producer → Kafka | p50 4 ms |
| Frame time → CV event in Kafka (includes inference) | p50 32 ms, p95 39 ms |
| Kafka → ClickHouse (Go ingester, 50 ms batches) | p50 12 ms, p95 ~15 ms |

## Benchmark

| Machine | Input | YOLO p50 | Pipeline FPS |
|---|---|---|---|
| Apple Silicon (MPS), yolov8n | KITTI 1242x374 | 8.6 ms | ~60 |
