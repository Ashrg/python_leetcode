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
        ru = clip((3.6 - min(dl, dr)) / 2.6, 0, 1) if fz >= 4.5 else 0.0
        yaw = (1.0 if dl < dr else -1.0) if ru > 0.2 else clip(-0.22 * fx - 4.0 * dx, -1, 1)

        jump = fy > -0.15 or (fy > -0.5 and dy > 0.05)
        pitch = -0.95 if jump else clip(0.3 + (90.0 - o["rod_line_angle"]) * 0.015, -0.5, 0.85)
        thi = 0.66 if jump else 0.62 + 0.06 * ru
        drag = clip(0.55 + 0.22 * ru - 1.8 * max(0.0, tp - 0.50), 0.28, 0.80)
        cb = max(0.0, -3.0 * dz) if ten < 0.42 else 0.0
        reel = 0.0 if (tp > thi or (slip > 0.3 and ten > 0.45)) else clip((thi - tp) * 3.8 + cb, 0, 1)
        return (reel, drag, yaw, pitch)
