from numpy import clip


class FishingPolicy:
    p = None

    def reset(self):
        self.p = None

    def act(self, o):
        fx, fy, fz, ten, slip = o["fish_x"], o["fish_y"], o["fish_z"], o["tension"], o["drag_slip_rate"]
        px, py, pz, pt = self.p or (fx, fy, fz, ten)
        dx, dy, dz, dt = fx - px, fy - py, fz - pz, ten - pt
        self.p = (fx, fy, fz, ten)

        tp = ten + 0.5 * dt
        ru = clip((4.0 - (o["reef_right_x"] - abs(fx))) / 3.0, 0, 1) if fz >= 4.5 else 0.0
        yaw = clip(-0.45 * fx - 6.0 * dx, -1, 1)

        pitch = -0.95 if (fy > -0.15 or (fy > -0.5 and dy > 0.05)) else 0.30
        thi = 0.75 if fz < 6.0 else 0.73 + 0.05 * ru
        drag = 0.98 if (ten < 0.12 and slip > 3.0) else clip(0.75 + 0.22 * ru - 1.5 * max(0.0, tp - 0.76), 0.72, 0.96)
        reel = 0.0 if (tp > thi or (slip > 0.3 and ten > 0.45)) else clip((thi - tp) * 9.0 + max(0.0, -3.0 * dz), 0, 1)
        return (reel, drag, yaw, pitch)
