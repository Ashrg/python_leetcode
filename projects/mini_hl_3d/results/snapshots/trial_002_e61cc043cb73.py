from numpy import clip


class FishingPolicy:
    def __init__(self):
        self.reset()

    def reset(self):
        self.p = None

    def act(self, o):
        fx, fy, fz, ten, slip = o["fish_x"], o["fish_y"], o["fish_z"], o["tension"], o["drag_slip_rate"]
        px, py, pz, pt = self.p or (fx, fy, fz, ten)
        dx, dy, dz, dt = fx - px, fy - py, fz - pz, ten - pt
        self.p = (fx, fy, fz, ten)

        tp = ten + 0.85 * dt
        dl, dr = fx - o["reef_left_x"], o["reef_right_x"] - fx
        ru = clip((3.0 - min(dl, dr)) / 2.5, 0, 1) if fz >= 4.5 else 0.0
        urg = max(ru, clip((o["line_length"] - 24.0) / 8.0, 0, 1))
        yaw = (1.0 if dl < dr else -1.0) if ru > 0.2 else clip(-0.16 * fx - 3.2 * dx, -1, 1)

        jump = fy > -0.15 or (fy > -0.55 and dy > 0.06)
        pitch = -0.95 if jump else clip(0.3 + (90.0 - o["rod_line_angle"]) * 0.015, -0.5, 0.85)
        thi = 0.66 if jump else 0.64 + 0.06 * urg
        drag = clip((0.55 if jump else 0.48 + 0.3 * urg) - 1.5 * max(0.0, tp - 0.56) - 0.15 * slip, 0.15, 0.85)
        reel = 0.0 if (slip > 0.15 or tp > thi) else clip((thi - tp) * 4.0 + max(0.0, -3.0 * dz), 0.2 if jump else 0.0, 1.0)
        return (reel, drag, yaw, pitch)
