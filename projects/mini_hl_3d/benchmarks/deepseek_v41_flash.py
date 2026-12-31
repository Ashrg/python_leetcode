class FishingPolicy:
    def reset(self):
        pass

    def act(self, obs):
        x = obs["fish_x"]
        y = obs["fish_y"]
        t = obs["tension"]
        s = obs["drag_slip_rate"]
        a = obs["rod_line_angle"]
        rl = obs["reef_left_x"]
        rr = obs["reef_right_x"]
        drag = max(0.2, min(0.85, 0.57 + 1.6 * (0.60 - t)))
        if t > 0.70 or (t > 0.57 and s > 0.5):
            drag = min(drag, 0.3)
        yaw = -max(-1.0, min(1.0, x / 1.8))
        if x > rr - 2.5:
            yaw = -1.0
        elif x < rl + 2.5:
            yaw = 1.0
        if (x > rr - 2.5 or x < rl + 2.5) and t < 0.64 and s < 0.5:
            drag = max(drag, 0.8)
        if y > -0.06:
            reel = 1.0
            pitch = -1.0
            drag = min(drag, 0.45)
        else:
            if t > 0.68 or (t > 0.54 and s > 0.4):
                reel = 0.0
            elif s > 1.0:
                reel = 0.2
            elif t < 0.44:
                reel = 1.0
            elif t < 0.56:
                reel = 0.8
            else:
                reel = 0.45
            pitch = 0.55 + 0.025 * (a - 100.0)
        return (reel, drag, yaw, pitch)
