"""4-Axis 3D Pro Fishing Heuristic Controller."""

from typing import Dict, Tuple


class FishingPolicy:
    """Evolving 4-axis 3D pro fishing controller."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.prev_x = 0.0
        self.prev_y = -1.0
        self.prev_z = 15.0
        self.prev_t = 0.45
        self.inited = False

    def act(self, obs: Dict[str, float]) -> Tuple[float, float, float, float]:
        fx = obs["fish_x"]
        fy = obs["fish_y"]
        fz = obs["fish_z"]
        line_len = obs["line_length"]
        ten = obs["tension"]
        slip = obs["drag_slip_rate"]
        ang = obs["rod_line_angle"]
        rl = obs["reef_left_x"]
        rr = obs["reef_right_x"]

        if not self.inited:
            vx = vy = vz = dt_t = 0.0
            self.inited = True
        else:
            vx = (fx - self.prev_x) * 20.0
            vy = (fy - self.prev_y) * 20.0
            vz = (fz - self.prev_z) * 20.0
            dt_t = ten - self.prev_t

        self.prev_x, self.prev_y, self.prev_z, self.prev_t = fx, fy, fz, ten

        t_pred = ten + 0.85 * dt_t

        dist_l = fx - rl
        dist_r = rr - fx
        reef_urg = 0.0
        if fz >= 4.5:
            min_reef = dist_l if dist_l < dist_r else dist_r
            reef_urg = max(0.0, min(1.0, (3.0 - min_reef) / 2.5))

        x_pred = fx + 0.35 * vx
        yaw = max(-1.0, min(1.0, -0.16 * x_pred - 0.10 * vx))
        if reef_urg > 0.2:
            yaw = 1.0 if dist_l < dist_r else -1.0

        jumping = fy > -0.15 or (fy > -0.55 and vy > 1.2)
        if jumping:
            pitch = -0.95
            drag = max(0.20, min(0.60, 0.55 - 1.2 * max(0.0, t_pred - 0.58)))
            reel = 0.0 if (t_pred > 0.66 or slip > 0.2) else max(0.2, min(1.0, (0.66 - t_pred) * 4.5))
            return (reel, drag, yaw, pitch)

        pitch = max(-0.5, min(0.85, 0.30 + (90.0 - ang) * 0.015))

        spool_urg = max(0.0, min(1.0, (line_len - 24.0) / 8.0))
        urg = reef_urg if reef_urg > spool_urg else spool_urg
        t_hi = 0.64 + 0.06 * urg

        drag = max(0.15, min(0.85, 0.48 + 0.30 * urg - 1.6 * max(0.0, t_pred - 0.56) - 0.15 * slip))

        if slip > 0.15 or t_pred > t_hi:
            reel = 0.0
        else:
            charge_boost = max(0.0, min(0.5, -vz * 0.15))
            reel = max(0.0, min(1.0, (t_hi - t_pred) * 3.8 + charge_boost))

        return (reel, drag, yaw, pitch)
