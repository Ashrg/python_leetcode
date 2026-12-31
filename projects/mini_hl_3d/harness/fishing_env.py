"""Pro-Grade Deterministic 3D Fishing Physics & Hydrodynamics Environment (v2 Pro).

Coordinate System (matches Three.js right-handed convention):
- Angler stands on shore dock at (0, 0, -1.2); rod butt sits at (0, 1.15, -1.2).
- +Z points out over the lake; X is left (-) / right (+); Y = 0 is the water surface.
- Lakebed slopes downward from shallow shore to deep water; left & right rocky reefs
  form underwater snag hazards.

4-Axis Continuous Angler Control:
  action = (reel_force, drag_setting, rod_yaw, rod_pitch)
  - reel_force   in [ 0.0, 1.0]: Reel crank speed (active line retrieval).
  - drag_setting in [ 0.0, 1.0]: Star-drag clutch threshold (controls slip vs braking).
  - rod_yaw      in [-1.0, 1.0]: Horizontal rod swing [-55 deg, +55 deg] (steer away from reefs).
  - rod_pitch    in [-1.0, 1.0]: Vertical rod elevation [5 deg low -> 75 deg high]:
      * High pitch lifts fish off bottom & maximizes parabolic shock absorption / pumping.
      * Low pitch ("bow to the fish") is critical during airborne JUMP head-shakes!
  (Backward compatible: 2-tuple (reel_force, rod_yaw) defaults drag=0.65, pitch=0.30.)

Hidden Physical & Ethological State (Partial Observability):
- 4 hidden fish species archetypes (BASS, CARP, PIKE, TROUT) with distinct mass,
  stamina, jump affinity, reef-diving affinity, and shore-charge behavior.
- 6 hidden behavioral states: CRUISE, BURST, JUMP (airborne y > 0), DIVE_REEF, CHARGE, TIRED.
- Hidden hook_hold integrity [0, 1], line_health abrasion [0, 1], and 1-frame tactile
  tension propagation delay + depth-dependent water refraction noise.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np


SPECIES_PROFILES: Dict[str, Dict[str, float]] = {
    "BASS": {
        "mass_min": 0.95,
        "mass_max": 1.35,
        "stamina_drain": 0.017,
        "burst_power": 15.2,
        "jump_prob": 0.42,
        "reef_prob": 0.20,
        "charge_prob": 0.14,
    },
    "CARP": {
        "mass_min": 1.30,
        "mass_max": 1.80,
        "stamina_drain": 0.011,
        "burst_power": 16.5,
        "jump_prob": 0.06,
        "reef_prob": 0.50,
        "charge_prob": 0.10,
    },
    "PIKE": {
        "mass_min": 1.05,
        "mass_max": 1.55,
        "stamina_drain": 0.019,
        "burst_power": 17.8,
        "jump_prob": 0.18,
        "reef_prob": 0.25,
        "charge_prob": 0.36,
    },
    "TROUT": {
        "mass_min": 0.80,
        "mass_max": 1.20,
        "stamina_drain": 0.016,
        "burst_power": 14.2,
        "jump_prob": 0.34,
        "reef_prob": 0.22,
        "charge_prob": 0.24,
    },
}
SPECIES_LIST = ["BASS", "CARP", "PIKE", "TROUT"]


class Fishing3DEnv:
    DT: float = 0.05  # 20 Hz physics simulation
    MAX_STEPS: int = 500  # 25 seconds max per fight
    LANDING_DIST: float = 2.4  # meters from shore to net & land
    MAX_LINE_LENGTH: float = 36.0  # meters before spool runs dry
    SLACK_TENSION_THRESHOLD: float = 0.08
    ROD_LENGTH: float = 2.55  # meters
    GRAVITY: float = 9.81

    def __init__(self) -> None:
        self._rng: np.random.Generator = np.random.default_rng(0)
        self.seed_val: int = 0
        self.step_count: int = 0
        self.done: bool = False

        # Environment geometry (visible features)
        self.reef_left_x: float = -7.5
        self.reef_right_x: float = 7.5
        self.reef_z_min: float = 5.5
        self.current_x: float = 0.0  # lateral water current (m/s)

        # Fish hidden physical & ethological state
        self.species: str = "BASS"
        self.profile: Dict[str, float] = SPECIES_PROFILES["BASS"]
        self.fish_pos: np.ndarray = np.zeros(3, dtype=np.float64)
        self.fish_vel: np.ndarray = np.zeros(3, dtype=np.float64)
        self.fish_mass: float = 1.1
        self.stamina: float = 1.0
        self.state: str = "CRUISE"  # CRUISE | BURST | JUMP | DIVE_REEF | CHARGE | TIRED
        self.state_timer: int = 0
        self.burst_dir: np.ndarray = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        self.reef_contact_steps: int = 0

        # Rod, reel & line mechanics
        self.rod_yaw: float = 0.0      # [-1, 1] -> [-55 deg, +55 deg]
        self.rod_pitch: float = 0.30   # [-1, 1] -> [5 deg, 75 deg]
        self.drag_setting: float = 0.65
        self.line_length: float = 18.0
        self.tension: float = 0.25
        self.prev_tension_obs: float = 0.25  # 1-frame tactile propagation delay
        self.drag_slip_rate: float = 0.0     # audible drag clicker payout speed (m/s)
        self.rod_line_angle: float = 80.0    # degrees between rod shaft and line
        self.line_health: float = 1.0        # degrades under abrasion / redline heat
        self.hook_hold: float = 1.0          # degrades on slack / airborne headshakes
        self.prev_tip_pos: np.ndarray = np.zeros(3, dtype=np.float64)

    def lakebed_y(self, z: float) -> float:
        """Sloping 3D lakebed depth (negative meters) as a function of offshore z."""
        return -min(4.2, 0.55 + 0.16 * max(0.0, z))

    def _in_reef_zone(self, pos: np.ndarray) -> bool:
        """Check whether fish/line is rubbing inside left or right underwater reef."""
        if pos[2] < self.reef_z_min:
            return False
        return bool(pos[0] <= self.reef_left_x or pos[0] >= self.reef_right_x)

    def reset(self, seed: int = 0) -> Dict[str, float]:
        self.seed_val = int(seed)
        self._rng = np.random.default_rng(self.seed_val)
        self.step_count = 0
        self.done = False

        # Deterministic species selection (balanced cycling + RNG personality)
        self.species = SPECIES_LIST[self.seed_val % len(SPECIES_LIST)]
        self.profile = SPECIES_PROFILES[self.species]

        # Lake structure: slightly variable reef corridor width & gentle lateral current
        half_corridor = float(self._rng.uniform(6.8, 8.6))
        self.reef_left_x = round(-half_corridor, 2)
        self.reef_right_x = round(half_corridor, 2)
        self.reef_z_min = 5.5
        self.current_x = float(self._rng.uniform(-0.45, 0.45))

        # Initial fish 3D spawn inside safe corridor
        init_z = float(self._rng.uniform(14.5, 22.0))
        init_x = float(self._rng.uniform(-4.5, 4.5))
        bed_y = self.lakebed_y(init_z)
        init_y = float(self._rng.uniform(max(bed_y + 0.35, -2.4), -0.45))
        self.fish_pos = np.array([init_x, init_y, init_z], dtype=np.float64)
        self.fish_vel = np.array(
            [self._rng.uniform(-0.9, 0.9), 0.0, self._rng.uniform(0.3, 1.3)],
            dtype=np.float64,
        )

        self.fish_mass = float(
            self._rng.uniform(self.profile["mass_min"], self.profile["mass_max"])
        )
        self.stamina = 1.0
        self.state = "CRUISE"
        self.state_timer = int(self._rng.integers(10, 24))
        self.burst_dir = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        self.reef_contact_steps = 0

        self.rod_yaw = 0.0
        self.rod_pitch = 0.30
        self.drag_setting = 0.65
        tip, _ = self._rod_geometry(tension=0.25)
        self.prev_tip_pos = tip.copy()
        dist_to_tip = float(np.linalg.norm(self.fish_pos - tip))
        self.line_length = dist_to_tip + 0.06
        self.tension = 0.26
        self.prev_tension_obs = 0.26
        self.drag_slip_rate = 0.0
        self.rod_line_angle = self._compute_rod_line_angle(tip)
        self.line_health = 1.0
        self.hook_hold = 1.0

        return self._get_obs()

    def _rod_geometry(self, tension: float) -> Tuple[np.ndarray, np.ndarray]:
        """Return (rod_tip_pos, rod_shaft_unit_vec) including yaw, pitch, and parabolic bend."""
        butt = np.array([0.0, 1.15, -1.2], dtype=np.float64)
        yaw_rad = self.rod_yaw * math.radians(55.0)
        # Base elevation from pitch [-1, 1] -> [5 deg, 75 deg], bent downward by tension
        base_elev = math.radians(40.0 + 35.0 * self.rod_pitch)
        bend_drop = 0.42 * min(1.15, max(0.0, tension))
        elev_rad = max(math.radians(-8.0), base_elev - bend_drop)

        horiz = self.ROD_LENGTH * math.cos(elev_rad)
        tip = np.array(
            [
                butt[0] + horiz * math.sin(yaw_rad),
                butt[1] + self.ROD_LENGTH * math.sin(elev_rad),
                butt[2] + horiz * math.cos(yaw_rad),
            ],
            dtype=np.float64,
        )
        shaft = tip - butt
        shaft_unit = shaft / (np.linalg.norm(shaft) + 1e-8)
        return tip, shaft_unit

    def _compute_rod_line_angle(self, tip: np.ndarray) -> float:
        """Compute angle in degrees between rod shaft (butt->tip) and outgoing line (tip->fish)."""
        butt = np.array([0.0, 1.15, -1.2], dtype=np.float64)
        rod_vec = tip - butt
        line_out = self.fish_pos - tip
        r_norm = float(np.linalg.norm(rod_vec)) + 1e-8
        l_norm = float(np.linalg.norm(line_out)) + 1e-8
        # Angle between (-rod_vec) and line_out so 90 deg = perpendicular, 0 deg = straight line
        cos_a = float(np.dot(-rod_vec, line_out)) / (r_norm * l_norm)
        cos_a = max(-1.0, min(1.0, cos_a))
        return math.degrees(math.acos(cos_a))

    def _update_fish_ai(self) -> np.ndarray:
        """Update 6-state species-specific fish ethology and return swimming thrust vector."""
        self.state_timer -= 1
        horiz_dist = math.hypot(float(self.fish_pos[0]), float(self.fish_pos[2]))
        away_unit = np.array(
            [self.fish_pos[0], 0.0, max(0.5, self.fish_pos[2])], dtype=np.float64
        )
        away_unit /= np.linalg.norm(away_unit) + 1e-8

        # Airborne JUMP terminates upon splashing back underwater
        if self.state == "JUMP":
            if self.fish_pos[1] <= -0.05 and self.fish_vel[1] < 0.0:
                self.state = "BURST" if self._rng.random() < 0.45 else "TIRED"
                self.state_timer = int(self._rng.integers(12, 24))
                # Post-splash lunge
                lat = float(self._rng.choice([-1.0, 1.0]) * self._rng.uniform(0.5, 1.1))
                vec = np.array([lat, -0.35, 0.9], dtype=np.float64)
                self.burst_dir = vec / (np.linalg.norm(vec) + 1e-8)
            else:
                # No water thrust while airborne (gravity rules in step())
                self.stamina = max(0.08, self.stamina - 0.014)
                return np.zeros(3, dtype=np.float64)

        if self.state_timer <= 0:
            if self.state == "CRUISE":
                roll = float(self._rng.random())
                energy_scale = 0.40 + 0.60 * self.stamina
                p_jump = self.profile["jump_prob"] * energy_scale * (1.2 if self.fish_pos[1] > -1.4 else 0.55)
                p_reef = self.profile["reef_prob"] * energy_scale
                p_charge = self.profile["charge_prob"] * energy_scale * (1.15 if horiz_dist > 8.0 else 0.3)
                p_burst = 0.38 * energy_scale

                if roll < p_jump and horiz_dist > 4.2:
                    # Launch upward out of the water!
                    self.state = "JUMP"
                    self.state_timer = 30
                    jump_vy = float(self._rng.uniform(4.4, 5.8))
                    jump_vx = float(self._rng.uniform(-2.0, 2.0))
                    jump_vz = float(self._rng.uniform(-0.8, 1.5))
                    self.fish_pos[1] = max(self.fish_pos[1], -0.18)
                    self.fish_vel = np.array([jump_vx, jump_vy, jump_vz], dtype=np.float64)
                    return np.zeros(3, dtype=np.float64)
                elif roll < p_jump + p_reef and self.fish_pos[2] > 6.0:
                    # Deliberate lateral dive toward the nearest rocky reef!
                    self.state = "DIVE_REEF"
                    self.state_timer = int(self._rng.integers(18, 34))
                    target_side = -1.0 if self.fish_pos[0] < 0.0 else 1.0
                    if abs(self.fish_pos[0]) < 1.2:
                        target_side = float(self._rng.choice([-1.0, 1.0]))
                    vec = np.array(
                        [target_side * 1.45, -0.35, float(self._rng.uniform(0.15, 0.55))],
                        dtype=np.float64,
                    )
                    self.burst_dir = vec / (np.linalg.norm(vec) + 1e-8)
                elif roll < p_jump + p_reef + p_charge and horiz_dist > 6.5:
                    # Sudden charge TOWARD shore to create slack line & throw the hook!
                    self.state = "CHARGE"
                    self.state_timer = int(self._rng.integers(14, 24))
                    lat = float(self._rng.uniform(-0.45, 0.45))
                    vec = np.array([lat, 0.12, -1.0], dtype=np.float64)
                    self.burst_dir = vec / (np.linalg.norm(vec) + 1e-8)
                elif roll < p_jump + p_reef + p_charge + p_burst:
                    self.state = "BURST"
                    self.state_timer = int(self._rng.integers(14, 28))
                    lat = float(self._rng.choice([-1.0, 1.0]) * self._rng.uniform(0.5, 1.2))
                    dive = float(self._rng.uniform(-0.40, 0.05))
                    away = float(self._rng.uniform(0.85, 1.35))
                    vec = np.array([lat, dive, away], dtype=np.float64)
                    self.burst_dir = vec / (np.linalg.norm(vec) + 1e-8)
                else:
                    self.state_timer = int(self._rng.integers(10, 20))
            elif self.state in ("BURST", "DIVE_REEF", "CHARGE"):
                self.state = "TIRED"
                self.state_timer = int(self._rng.integers(16, 30))
            else:  # TIRED -> CRUISE
                self.state = "CRUISE"
                self.state_timer = int(self._rng.integers(10, 20))

        base_bp = self.profile["burst_power"]
        drain = self.profile["stamina_drain"]

        if self.state == "BURST":
            power = (base_bp + 5.2 * self.stamina) * self.fish_mass
            self.stamina = max(0.08, self.stamina - drain)
            swim_force = power * self.burst_dir
        elif self.state == "DIVE_REEF":
            power = (base_bp * 0.92 + 4.5 * self.stamina) * self.fish_mass
            self.stamina = max(0.08, self.stamina - drain * 0.9)
            swim_force = power * self.burst_dir
        elif self.state == "CHARGE":
            # Sprints toward shore — creates dangerous slack if angler doesn't crank fast!
            power = (11.5 + 3.8 * self.stamina) * self.fish_mass
            self.stamina = max(0.08, self.stamina - drain * 0.8)
            swim_force = power * self.burst_dir
        elif self.state == "CRUISE":
            power = (3.4 + 2.2 * self.stamina) * self.fish_mass
            self.stamina = max(0.08, self.stamina - 0.004)
            wobble = float(math.sin(self.step_count * 0.28 + self.seed_val)) * 0.72
            dir_vec = away_unit + np.array([wobble, 0.0, 0.15], dtype=np.float64)
            dir_vec /= np.linalg.norm(dir_vec) + 1e-8
            swim_force = power * dir_vec
        else:  # TIRED
            power = 1.25 * self.fish_mass
            self.stamina = min(1.0, self.stamina + 0.003)
            swim_force = power * away_unit

        # Keep underwater fish between lakebed and surface when not jumping
        bed_y = self.lakebed_y(float(self.fish_pos[2]))
        if self.fish_pos[1] > -0.25:
            swim_force[1] -= 4.5
        elif self.fish_pos[1] < bed_y + 0.30:
            swim_force[1] += 4.5

        # Near-shore panic lunge
        if horiz_dist < 3.4 and self.state != "TIRED":
            swim_force += 2.2 * self.fish_mass * away_unit

        return swim_force

    def step(self, action: Any) -> Tuple[Dict[str, float], float, bool, Dict[str, Any]]:
        if self.done:
            raise RuntimeError("Cannot call step() on a terminated episode. Call reset() first.")

        # Parse 4D (or backward-compatible 2D) action
        if isinstance(action, dict):
            raw_reel = float(action.get("reel_force", 0.0))
            raw_drag = float(action.get("drag_setting", 0.65))
            raw_yaw = float(action.get("rod_yaw", 0.0))
            raw_pitch = float(action.get("rod_pitch", 0.30))
        elif isinstance(action, (tuple, list, np.ndarray)):
            if len(action) >= 4:
                raw_reel, raw_drag, raw_yaw, raw_pitch = (
                    float(action[0]),
                    float(action[1]),
                    float(action[2]),
                    float(action[3]),
                )
            elif len(action) == 3:
                raw_reel, raw_drag, raw_yaw = float(action[0]), float(action[1]), float(action[2])
                raw_pitch = 0.30
            elif len(action) == 2:
                raw_reel, raw_yaw = float(action[0]), float(action[1])
                raw_drag, raw_pitch = 0.65, 0.30
            else:
                raw_reel, raw_drag, raw_yaw, raw_pitch = float(action[0]), 0.65, 0.0, 0.30
        else:
            raw_reel, raw_drag, raw_yaw, raw_pitch = float(action), 0.65, 0.0, 0.30

        reel_force = min(1.0, max(0.0, raw_reel))
        self.drag_setting = min(1.0, max(0.08, raw_drag))
        target_yaw = min(1.0, max(-1.0, raw_yaw))
        target_pitch = min(1.0, max(-1.0, raw_pitch))

        # Physical inertia on rod movement (yaw & pitch)
        self.rod_yaw += min(0.18, max(-0.18, target_yaw - self.rod_yaw))
        self.rod_pitch += min(0.22, max(-0.22, target_pitch - self.rod_pitch))

        # Save previous tension for 1-frame tactile lag
        self.prev_tension_obs = self.tension
        prev_shore_dist = math.hypot(float(self.fish_pos[0]), float(self.fish_pos[2]))
        self.step_count += 1

        # 1. Fish ethology & swimming force
        swim_force = self._update_fish_ai()
        is_airborne = self.fish_pos[1] > 0.0

        # 2. Rod geometry, pumping velocity, and parabolic shock absorption
        tip_pos, _ = self._rod_geometry(self.tension)
        tip_vel = (tip_pos - self.prev_tip_pos) / self.DT
        self.prev_tip_pos = tip_pos.copy()

        line_vec = tip_pos - self.fish_pos
        dist_to_tip = float(np.linalg.norm(line_vec))
        line_unit = line_vec / (dist_to_tip + 1e-8)
        self.rod_line_angle = self._compute_rod_line_angle(tip_pos)

        # Parabolic shock absorption depends on rod-to-line angle (optimal 65-115 deg)
        # Pointing straight at fish (<25 deg) gives almost NO rod flex buffering!
        angle_eff = math.sin(math.radians(max(12.0, min(155.0, self.rod_line_angle))))
        fish_angle = math.atan2(float(self.fish_pos[0]), max(0.5, float(self.fish_pos[2])))
        ideal_counter_yaw = max(-1.0, min(1.0, -fish_angle / math.radians(40.0)))
        yaw_align = max(0.0, 1.0 - 0.65 * abs(self.rod_yaw - ideal_counter_yaw))
        shock_damping = 1.0 - 0.24 * angle_eff * (0.55 + 0.45 * yaw_align)  # [0.76, 1.0]

        # 3. Reel retrieval & Star-Drag clutch physics
        outward_speed = float(-np.dot(self.fish_vel - tip_vel * 0.45, line_unit))
        outward_swim_pull = max(0.0, float(-np.dot(swim_force, line_unit)))

        # Star drag threshold: clutch slips smoothly when pull exceeds drag_setting
        drag_threshold = 0.14 + 0.92 * self.drag_setting
        raw_pull_load = (
            (0.055 * outward_swim_pull + 0.18 * max(0.0, outward_speed)) * shock_damping
        )

        # Reeling efficiency drops if drag is actively slipping (cranking against screaming drag!)
        # Bugfix caught via HL trajectory audit: only a TAUT line can transmit pull to slip the spool!
        pre_stretch = dist_to_tip - self.line_length
        self.drag_slip_rate = 0.0
        crank_against_slip = False
        if pre_stretch > -0.18 and raw_pull_load > drag_threshold:
            self.drag_slip_rate = 6.2 * (raw_pull_load - drag_threshold) * (1.25 - 0.70 * self.drag_setting)
            self.line_length += max(0.0, self.drag_slip_rate) * self.DT
            if reel_force > 0.35:
                crank_against_slip = True
        else:
            # Effective line retrieval (fast when fish charges toward shore or is tired!)
            reel_in_speed = 6.4 * (reel_force ** 1.25) * max(0.18, 1.18 - self.tension)
            self.line_length -= reel_in_speed * self.DT

        if self.drag_setting < 0.12 and reel_force < 0.05:
            self.line_length += 1.6 * self.DT
        self.line_length = max(0.6, self.line_length)

        # 4. Line tension, abrasion, and hook hold physics
        stretch = dist_to_tip - self.line_length
        if is_airborne:
            # Airborne fish has no water drag -> tension drops sharply unless actively reeled!
            base_air_t = 0.03 + 0.36 * reel_force + max(0.0, stretch) * 0.28
            target_tension = base_air_t * (0.95 if self.rod_pitch < -0.15 else 0.72)
        elif stretch > -0.18:
            # Authentic Star-Drag clutch physics: when drag slips, the clutch caps steady load
            # near drag_threshold + damped shock overshoot (unless angler locks drag or cranks vs slip)
            if raw_pull_load > drag_threshold:
                effective_load = drag_threshold + 0.26 * (raw_pull_load - drag_threshold)
            else:
                effective_load = raw_pull_load
            drag_cap_term = 0.22 * self.drag_setting + 0.18 * reel_force
            pull_term = effective_load * (0.42 + 0.56 * self.drag_setting)
            if crank_against_slip:
                pull_term += 0.22 * reel_force  # cranking vs screaming drag spikes tension & twists line
            target_tension = (drag_cap_term + pull_term + max(0.0, stretch) * 0.36) * shock_damping
        else:
            # Line is slack (e.g., fish charging toward shore faster than reeling!)
            target_tension = max(0.0, 0.03 * reel_force)

        self.tension = 0.62 * self.tension + 0.38 * max(0.0, target_tension)

        # Line health degradation (redline fatigue + reef abrasion + cranking vs slip)
        in_reef = self._in_reef_zone(self.fish_pos)
        if in_reef:
            self.reef_contact_steps += 1
            # Scraping line across jagged rocks rapidly shreds line health!
            self.line_health = max(0.0, self.line_health - (0.055 + 0.065 * self.tension))
        else:
            self.reef_contact_steps = max(0, self.reef_contact_steps - 1)

        if self.tension > 0.86:
            self.line_health = max(0.0, self.line_health - 0.035 * (self.tension - 0.86) / 0.14)
        if crank_against_slip:
            self.line_health = max(0.0, self.line_health - 0.015 * reel_force)

        # Hook hold degradation (slack line + airborne headshake without bowing rod!)
        if is_airborne:
            # Airborne head-shake! If angler keeps rod HIGH (pitch > -0.1) or line slack,
            # fish violently throws the lure! Bowing the rod (pitch < -0.25) + reeling protects hook.
            bow_bonus = max(0.0, min(1.0, (-self.rod_pitch + 0.15) / 0.85))
            taut_bonus = 1.0 if self.tension >= 0.12 else 0.22
            shake_damage = 0.125 * (1.0 - 0.78 * bow_bonus * taut_bonus)
            self.hook_hold = max(0.0, self.hook_hold - shake_damage)
        elif self.tension < self.SLACK_TENSION_THRESHOLD:
            self.hook_hold = max(0.0, self.hook_hold - 0.048)
        elif 0.16 <= self.tension <= 0.80:
            # Steady pressure keeps hook pinned
            self.hook_hold = min(1.0, self.hook_hold + 0.010)

        # 5. Physical force integration on fish
        line_pull_mag = max(0.0, (self.tension ** 1.12) * 24.5) if stretch > -0.18 else 0.0
        # Active 3D side-steering force from rod_yaw (critical to pull fish away from reefs!)
        # Pulling rod LEFT (rod_yaw < 0) exerts leftward force; RIGHT exerts rightward force.
        lateral_steer = np.array(
            [8.8 * self.rod_yaw * max(0.20, self.tension), 0.0, 0.0],
            dtype=np.float64,
        )
        # Vertical lifting force from high rod pitch (helps lift bottom-hugging carp)
        lift_force = np.array(
            [0.0, 2.2 * max(0.0, self.rod_pitch) * self.tension, 0.0],
            dtype=np.float64,
        )

        if is_airborne:
            gravity_force = np.array([0.0, -self.GRAVITY * self.fish_mass, 0.0], dtype=np.float64)
            air_drag = -0.18 * self.fish_vel
            total_force = gravity_force + 0.45 * line_pull_mag * line_unit + air_drag
        else:
            # Relative water velocity including lateral lake current
            rel_vel = self.fish_vel - np.array([self.current_x, 0.0, 0.0], dtype=np.float64)
            water_drag = -2.15 * rel_vel
            total_force = swim_force + line_pull_mag * line_unit + lateral_steer + lift_force + water_drag

        accel = total_force / self.fish_mass
        self.fish_vel += accel * self.DT
        self.fish_pos += self.fish_vel * self.DT

        # Enforce lakebed & shore wall collisions (allow fish_pos[1] > 0 during JUMP!)
        bed_y = self.lakebed_y(float(self.fish_pos[2]))
        if self.fish_pos[1] < bed_y:
            self.fish_pos[1] = bed_y
            self.fish_vel[1] = max(0.0, float(self.fish_vel[1]))
        if self.state != "JUMP" and self.fish_pos[1] > -0.06:
            self.fish_pos[1] = -0.06
            self.fish_vel[1] = min(0.0, float(self.fish_vel[1]))
        self.fish_pos[2] = max(0.30, float(self.fish_pos[2]))

        # Keep taut line geometry consistent
        new_tip, _ = self._rod_geometry(self.tension)
        new_dist_to_tip = float(np.linalg.norm(new_tip - self.fish_pos))
        if new_dist_to_tip > self.line_length + 0.40:
            self.line_length = new_dist_to_tip - 0.16

        # 6. Reward & Termination Check
        curr_shore_dist = math.hypot(float(self.fish_pos[0]), float(self.fish_pos[2]))
        progress = prev_shore_dist - curr_shore_dist
        reward = 2.0 * progress - 0.045
        if self.tension > 0.88:
            reward -= 0.25 * (self.tension - 0.88) / 0.12
        if in_reef:
            reward -= 0.35

        effective_break_limit = 0.58 + 0.42 * self.line_health
        outcome = "running"
        if self.line_health <= 0.0 or (in_reef and self.reef_contact_steps >= 14):
            self.done = True
            outcome = "snagged_reef" if in_reef else "line_break"
            reward -= 55.0
        elif self.tension >= effective_break_limit:
            self.done = True
            outcome = "line_break"
            reward -= 55.0
        elif self.hook_hold <= 0.0:
            self.done = True
            outcome = "hook_thrown"
            reward -= 55.0
        elif self.line_length >= self.MAX_LINE_LENGTH:
            self.done = True
            outcome = "spooled"
            reward -= 55.0
        elif curr_shore_dist <= self.LANDING_DIST and self.fish_pos[1] <= 0.05:
            self.done = True
            outcome = "landed"
            reward += 110.0
        elif self.step_count >= self.MAX_STEPS:
            self.done = True
            outcome = "timeout"

        info = {
            "outcome": outcome,
            "species": self.species,
            "shore_dist": round(curr_shore_dist, 3),
            "tension": round(self.tension, 3),
            "fish_state": self.state,
            "reel_force": round(reel_force, 3),
            "drag_setting": round(self.drag_setting, 3),
            "rod_yaw": round(self.rod_yaw, 3),
            "rod_pitch": round(self.rod_pitch, 3),
            "line_health": round(self.line_health, 3),
            "hook_hold": round(self.hook_hold, 3),
            "in_reef": in_reef,
        }
        return self._get_obs(), float(reward), self.done, info

    def _get_obs(self) -> Dict[str, float]:
        """Return realistic human-angler observable readings (with lag & refraction noise)."""
        depth_factor = 1.0 + 0.35 * max(0.0, -float(self.fish_pos[1]))
        pos_std = 0.022 * depth_factor if self.fish_pos[1] <= 0.0 else 0.012
        nx = float(self._rng.normal(0.0, pos_std))
        nz = float(self._rng.normal(0.0, pos_std))
        t_noise = float(self._rng.normal(0.0, 0.015))
        delayed_t = max(0.0, min(1.2, self.prev_tension_obs + t_noise))

        return {
            "fish_x": round(float(self.fish_pos[0]) + nx, 4),
            "fish_y": round(float(self.fish_pos[1]), 4),
            "fish_z": round(max(0.2, float(self.fish_pos[2]) + nz), 4),
            "line_length": round(float(self.line_length), 4),
            "tension": round(delayed_t, 4),
            "drag_slip_rate": round(float(self.drag_slip_rate), 4),
            "rod_yaw": round(float(self.rod_yaw), 4),
            "rod_pitch": round(float(self.rod_pitch), 4),
            "rod_line_angle": round(float(self.rod_line_angle), 2),
            "reef_left_x": float(self.reef_left_x),
            "reef_right_x": float(self.reef_right_x),
            "bottom_y": round(self.lakebed_y(float(self.fish_pos[2])), 3),
            "step": float(self.step_count),
        }

    def export_render_frame(self) -> Dict[str, Any]:
        """Export ground-truth 3D state ONLY for Three.js visualization replay."""
        tip, _ = self._rod_geometry(self.tension)
        return {
            "step": self.step_count,
            "species": self.species,
            "fish": [round(float(v), 3) for v in self.fish_pos],
            "fish_vel": [round(float(v), 3) for v in self.fish_vel],
            "fish_state": self.state,
            "stamina": round(float(self.stamina), 3),
            "rod_tip": [round(float(v), 3) for v in tip],
            "rod_yaw": round(float(self.rod_yaw), 3),
            "rod_pitch": round(float(self.rod_pitch), 3),
            "drag_setting": round(float(self.drag_setting), 3),
            "drag_slip_rate": round(float(self.drag_slip_rate), 3),
            "line_length": round(float(self.line_length), 3),
            "tension": round(float(self.tension), 3),
            "line_health": round(float(self.line_health), 3),
            "hook_hold": round(float(self.hook_hold), 3),
            "reef_left_x": float(self.reef_left_x),
            "reef_right_x": float(self.reef_right_x),
            "reef_z_min": float(self.reef_z_min),
            "current_x": round(float(self.current_x), 3),
        }
