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

        tp = ten + 0.35 * dt
        ru = clip((4.5 - (o["reef_right_x"] - abs(fx))) / 3.0, 0, 1) if fz >= 4.5 else 0.0
        yaw = clip(-0.48 * fx - 6.5 * dx, -1, 1)

        pitch = -0.95 if (fy > -0.12 or (fy > -0.45 and dy > 0.05)) else 0.32
        thi = 0.74 + 0.05 * ru
        drag = clip(0.76 + 0.22 * ru - 1.8 * max(0.0, tp - 0.74), 0.70, 0.98)
        reel = 0.0 if (tp > thi or (slip > 0.35 and ten > 0.48)) else clip((thi - tp) * 9.0 + max(0.0, -4.0 * dz), 0, 1)
        return (reel, drag, yaw, pitch)
