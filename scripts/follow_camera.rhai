// The camera of the demo: it stays behind its target, and says which keys to press.
//@setting target = object "" Whom it follows
//@setting back = 6.0 (1 to 30) How far behind it stays
//@setting up = 3.0 (0 to 20) How far above

fn late_update(dt) {
    if this.target == "" { return; }
    let goal = position(this.target);
    let part = 1.0 - (-dt * 5.0).exp();
    this.x += (goal.x - this.x) * part;
    this.y += (goal.y + this.up - this.y) * part;
    this.z += (goal.z + this.back - this.z) * part;
    message("Arrows or WASD: walk     Shift: run");
}
