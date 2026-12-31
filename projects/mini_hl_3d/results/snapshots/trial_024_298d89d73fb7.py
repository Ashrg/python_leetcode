from numpy import clip


class FishingPolicy:
    p = None

    def reset(self):
        self.p = None

    def act(self, o):
        fx, fy, fz, ten, slip = o["fish_x"], o["fish_y"], o["fish_z"], o["tension"], o["drag_slip_rate"]
        px, py, pz, pt = self.p or (fx, fy, fz, ten)
        dx, dy, dt = fx - px, fy - py, ten - pt
        self.p = (fx, fy, fz, ten)

        tp = ten + 0.45 * dt
        ru = clip((4.0 - (o["reef_right_x"] - abs(fx))) / 3.0, 0, 1) if fz >= 4.5 else 0.0
        yaw = clip(-0.45 * fx - 6.0 * dx, -1, 1)

        pitch = -0.95 if (fy > -0.15 or (fy > -0.5 and dy > 0.05)) else 0.35
        thi = 0.77 if fz < 7.0 else 0.73 + 0.05 * ru
        base_d = 0.84 if fz < 7.0 else 0.74 + 0.22 * ru
        drag = clip(base_d - 1.5 * max(0.0, tp - 0.76), 0.70, 0.96)
        reel = 0.0 if (tp > thi or (slip > 0.8 and ten > 0.52)) else clip((thi - tp) * 12.0, 0, 1)
        return (reel, drag, yaw, pitch)
