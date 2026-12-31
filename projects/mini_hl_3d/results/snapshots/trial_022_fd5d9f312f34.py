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
        yaw = clip(-0.60 * fx - 7.5 * dx, -1, 1)

        pitch = -0.95 if (fy > -0.10 or (fy > -0.40 and dy > 0.06)) else 0.22
        thi = 0.75 + 0.04 * ru
        drag = clip(0.76 + 0.22 * ru - 2.0 * max(0.0, tp - 0.74), 0.68, 0.96)
        reel = 0.0 if (tp > thi or (slip > 0.3 and ten > 0.45)) else clip((thi - tp) * 10.0 + max(0.0, -3.0 * dz), 0, 1)
        return (reel, drag, yaw, pitch)
