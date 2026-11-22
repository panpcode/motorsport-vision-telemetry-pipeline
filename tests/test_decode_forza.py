import struct

from decode_forza import decode


def packet(game_ms, lap=0, speed_ms=0.0, throttle=0, steer=0, yaw_rate=0.0, race_on=1):
    # A 331-byte Forza Motorsport packet with only the fields we test filled in
    p = bytearray(331)
    struct.pack_into("<iI", p, 0, race_on, game_ms)
    struct.pack_into("<f", p, 48, yaw_rate)   # angular velocity around the up axis, rad/s
    struct.pack_into("<f", p, 244, speed_ms)
    struct.pack_into("<H", p, 300, lap)
    struct.pack_into("<B", p, 303, throttle)
    struct.pack_into("<b", p, 308, steer)
    return p


def write_raw(path, packets):
    # Same format as record_udp_telemetry.py: PC time in ns, packet as hex
    with open(path, "w") as f:
        f.write("ts_ns,packet_hex\n")
        for pc_ms, p in packets:
            f.write(f"{pc_ms * 1_000_000},{p.hex()}\n")


def test_units_and_signs(tmp_path):
    # Game units become ours: m/s -> km/h, 0-255 -> %, and left turns are positive
    raw = tmp_path / "telemetry_x.csv"
    write_raw(raw, [(1000, packet(5000, lap=2, speed_ms=50, throttle=255, steer=-127, yaw_rate=-0.5))])
    rows, _ = decode(raw)
    r = rows[0]
    assert r["speed_kmh"] == 180
    assert r["throttle"] == 100
    assert r["lap"] == 2
    assert r["steer"] == 1.0                       # full left
    assert round(r["yaw_rate_deg_s"], 1) == 28.6   # turning left


def test_menu_packets_dropped(tmp_path):
    # Packets sent in menus (race not on) are not telemetry
    raw = tmp_path / "telemetry_x.csv"
    write_raw(raw, [(1000, packet(5000)), (1016, packet(5016, race_on=0))])
    rows, _ = decode(raw)
    assert len(rows) == 1


def test_wifi_delay_removed(tmp_path):
    # Packets sent every 16 ms by the game, but one arrives 40 ms late over Wi-Fi.
    # Times come from the game clock, so they stay 16 ms apart and in order.
    raw = tmp_path / "telemetry_x.csv"
    write_raw(raw, [(1000, packet(5000)), (1056, packet(5016)), (1032, packet(5032))])
    rows, _ = decode(raw)
    times = [r["ts_ms"] for r in rows]
    assert times == [1000, 1016, 1032]


def test_wifi_stall_does_not_shift_time(tmp_path):
    # 10 s at 60 Hz; from 4 s to 6 s every packet arrives 250 ms late (one whole 2 s window).
    # The times must still follow the game clock, 16 ms apart.
    raw = tmp_path / "telemetry_x.csv"
    pkts = [(1000 + g + (250 if 4000 <= g < 6000 else 0), packet(5000 + g)) for g in range(0, 10_000, 16)]
    write_raw(raw, pkts)
    rows, _ = decode(raw)
    assert all(b["ts_ms"] - a["ts_ms"] == 16 for a, b in zip(rows, rows[1:]))
