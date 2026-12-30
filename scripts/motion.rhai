// The body of a model takes, ten times a second, the moment of its animations that fits best what is asked of it:
// where it should go, and how its feet and its hips move now. There is no state and no transition to draw.
//
// The object is a model with animations that really go somewhere, with "Goes with its animation" and
// "Turns with its animation" ticked in Details, under Head and body.

//@setting keys = true Goes where the arrows, WASD or the left stick say
//@setting camera = object "" The arrows are seen from this camera. Empty: from the scene
//@setting follow = object "" Goes to this object instead
//@setting near = 1.6 (0 to 20) How far from it it stops
//@setting run_from = 5.0 (0 to 100) Farther than this from it, it runs
//@setting walk = 1.5 (0 to 10) How fast it wants to walk
//@setting run = 3.6 (0 to 20) How fast it wants to run
//@setting quick = 0.22 (0.05 to 1) In how many seconds it wants to be at its new speed
//@setting every_so = 0.1 (0.03 to 1) Seconds between two choices
//@setting fade = 0.25 (0 to 1) Seconds that a new pose takes to replace the one before
//@setting way_counts = 1.0 (0 to 5) How much the way to come counts
//@setting look_counts = 1.0 (0 to 5) How much the turn to come counts
//@setting feet_count = 0.6 (0 to 5) How much the feet count: more gives softer changes, and slower answers
//@setting speed_counts = 1.0 (0 to 5) How much the speed of the hips counts
//@setting end_counts = 0.2 (0 to 5) How much it prefers an animation that goes round to one that ends
//@setting help_turn = 60 (0 to 720) Degrees in a second that it may turn by itself, to end a turn that no animation has
//@setting leave_out = "" Words of the names of animations that it must not take, with commas

// The moments to come that are compared, in seconds.
fn ahead() { [0.2, 0.4, 0.7] }

fn start() {
    this.ready = false;
    this.table = ();
    this.want_x = 0.0;
    this.want_z = 0.0;
    this.changes = 0;
    this.chosen = 0;
    this.next = 0.0;
    this.asked_x = 0.0;
    this.asked_z = 0.0;
    this.learn();
}

// ---------------------------------------------------------------- what the animations hold

fn learn() {
    while animations(this.name).is_empty() { wait(0); }
    let left_out = this.leave_out.to_lower().split(",");
    let names = [];
    for name in animations(this.name) {
        let kept = true;
        for word in left_out {
            word.trim();
            if word != "" && name.to_lower().contains(word) { kept = false; }
        }
        if kept { names.push(name); }
    }
    while bone_in(this.name, names[0], 0.0, "Left foot") == () { wait(0); }
    if !this.took_from_another(names) { this.read(names); }
    this.weights = this.weigh(this.sums, this.squares, this.moments.len());
    this.ready = true;
}

// Bodies that are the same share what the first one reads: a crowd reads its animations once.
fn took_from_another(names) {
    let foot = bone_in(this.name, names[0], 0.0, "Left foot");
    let key = "motion of";
    for name in names { key += " " + name; }
    key += " " + (foot.x * 1000.0).round() + " " + (foot.y * 1000.0).round() + " " + (foot.z * 1000.0).round();
    let first = get_var(key);
    if type_of(first) != "string" || first == this.name || !exists(first) || value_of(first, "motion_key") != key {
        this.motion_key = key;
        set_var(key, this.name);
        return false;
    }
    while exists(first) && value_of(first, "table") == () { wait(0); }
    if !exists(first) { return false; }
    this.ends = value_of(first, "ends");
    this.moments = value_of(first, "moments");
    this.sums = value_of(first, "sums");
    this.squares = value_of(first, "squares");
    this.table = value_of(first, "table");
    true
}

fn read(names) {
    this.ends = #{};
    let rows = [];
    let moments = [];
    let sums = [];
    let squares = [];
    let most = 0.0;
    let read = 0;
    for name in names {
        let long = animation_length(this.name, name);
        let round = this.goes_round(name, long);
        this.ends[name] = if round { 0.0 } else { 1.0 };
        // near the end of an animation that does not start again, nobody knows what comes next
        let last = if round { long - 0.01 } else { long - ahead()[2] };
        let time = 0.0;
        while time < last {
            let row = this.row_of(name, time);
            if sums.is_empty() { for part in row { sums.push(0.0); squares.push(0.0); } }
            for (part, index) in row {
                sums[index] += part;
                squares[index] += part * part;
            }
            most = max(most, row[4].abs() + row[5].abs());
            rows.push(row);
            moments.push([name, time]);
            time += 0.0667;
        }
        // a little at each picture: the game does not stop while it reads
        if rows.len() > read + 40 { read = rows.len(); wait(0); }
    }
    if most < 0.3 {
        throw "no animation of " + this.name + " goes anywhere. It needs animations whose hips move ahead in the file, "
            + "with \"Goes with its animation\" and \"Turns with its animation\" ticked in Details";
    }
    this.moments = moments;
    this.sums = sums;
    this.squares = squares;
    this.table = table_of(rows);
}

// Its last pose is its first one, and it does the same thing from one end to the other.
fn goes_round(name, long) {
    for foot in ["Left foot", "Right foot"] {
        let a = bone_in(this.name, name, 0.0, foot);
        let b = bone_in(this.name, name, long - 0.001, foot);
        if (a.x - b.x).abs() + (a.y - b.y).abs() + (a.z - b.z).abs() > 0.08 { return false; }
    }
    let a = moved_in(this.name, name, 0.0, long / 2.0);
    let b = moved_in(this.name, name, long / 2.0, long);
    let far = (a.x - b.x).abs() + (a.z - b.z).abs();
    far < 0.05 + (a.z.abs() + b.z.abs()) * 0.1 && (a.turn - b.turn).abs() < 8.0
}

// A moment of an animation in numbers: the way to come, the turn to come, both feet, the speed of the hips, and
// whether the animation ends.
fn row_of(name, time) {
    let row = [];
    let turns = [];
    for later in ahead() {
        let way = moved_in(this.name, name, time, time + later);
        row.push(way.x);
        row.push(way.z);
        let turn = way.turn.to_radians();
        turns.push(sin(turn));
        turns.push(cos(turn));
    }
    row + turns + this.feet_of(name, time) + [this.ends[name]]
}

fn feet_of(name, time) {
    let row = [];
    for foot in ["Left foot", "Right foot"] {
        let now = bone_in(this.name, name, time, foot);
        let next = bone_in(this.name, name, time + 0.05, foot);
        row += [now.x, now.y, now.z, (next.x - now.x) * 20.0, (next.y - now.y) * 20.0, (next.z - now.z) * 20.0];
    }
    let way = moved_in(this.name, name, time, time + 0.05);
    row + [way.x * 20.0, way.z * 20.0]
}

// Meters, meters each second and turns do not compare: each family of numbers counts by how much it changes from
// one moment to another, then by its setting.
fn weigh(sums, squares, count) {
    let weights = [];
    for family in [
        [0, 6, this.way_counts],
        [6, 12, this.look_counts],
        [12, 15, this.feet_count], [15, 18, this.feet_count],
        [18, 21, this.feet_count], [21, 24, this.feet_count],
        [24, 26, this.speed_counts],
    ] {
        let spread = 0.0;
        for index in family[0]..family[1] {
            let middle = sums[index] / count;
            spread += squares[index] / count - middle * middle;
        }
        let weight = if spread > 0.000001 { family[2] * family[2] / spread } else { 0.0 };
        for index in family[0]..family[1] { weights.push(weight); }
    }
    weights.push(this.end_counts * this.end_counts);
    weights
}

// ---------------------------------------------------------------- what is asked of it

// Another script can lead it: call_on("Guard", "lead", [1.5, 0]) asks for 1.5 meters each second along x.
fn lead(x, z) {
    this.keys = false;
    this.follow = "";
    this.want_x = x;
    this.want_z = z;
}

fn read_wish() {
    if this.follow != "" {
        if !exists(this.follow) { this.want_x = 0.0; this.want_z = 0.0; return; }
        let goal = position(this.follow);
        let dx = goal.x - this.x;
        let dz = goal.z - this.z;
        let far = (dx * dx + dz * dz).sqrt();
        // once it stands, it waits for a real distance before it leaves
        let standing = this.want_x == 0.0 && this.want_z == 0.0;
        let speed = if far > this.run_from { this.run } else { this.walk };
        if far < this.near || (standing && far < this.near + 0.6) { speed = 0.0; }
        this.want_x = dx / max(far, 0.01) * speed;
        this.want_z = dz / max(far, 0.01) * speed;
        return;
    }
    if !this.keys { return; }
    let side = stick_x();
    let front = stick_y();
    if key("left") || key("a") { side -= 1.0; }
    if key("right") || key("d") { side += 1.0; }
    if key("up") || key("w") { front += 1.0; }
    if key("down") || key("s") { front -= 1.0; }
    let long = (side * side + front * front).sqrt();
    let speed = if key("shift") { this.run } else { this.walk };
    if long < 0.2 { speed = 0.0; }
    let angle = if this.camera == "" { 0.0 } else { rotation(this.camera).y.to_radians() };
    side = side / max(long, 0.01) * speed;
    front = front / max(long, 0.01) * speed;
    this.want_x = side * cos(angle) - front * sin(angle);
    this.want_z = -side * sin(angle) - front * cos(angle);
}

fn update(dt) {
    this.read_wish();
    if !this.ready { return; }
    let speed = (this.want_x * this.want_x + this.want_z * this.want_z).sqrt();
    let turn = if speed > 0.1 { delta_angle(this.ry, atan(this.want_x, this.want_z).to_degrees()) } else { 0.0 };
    if speed > 0.1 { this.end_the_turn(turn, dt); }
    let other = (this.want_x - this.asked_x).abs() + (this.want_z - this.asked_z).abs() > 0.8;
    this.next -= dt;
    if this.next > 0.0 && !other { return; }
    this.next = this.every_so;
    this.asked_x = this.want_x;
    this.asked_z = this.want_z;
    this.choose(turn.to_radians());
}

// The part of a small turn that the animation is not about to do by itself.
fn end_the_turn(turn, dt) {
    let coming = moved_in(this.name, animation_playing(this.name), animation_time(this.name), animation_time(this.name) + 0.5);
    let rest = if coming == () { turn } else { turn - coming.turn };
    if turn.abs() < 50.0 && rest.abs() < 50.0 {
        this.ry += rest * min(1.0, this.help_turn * dt / max(rest.abs(), 15.0));
    }
}

// ---------------------------------------------------------------- the choice

fn choose(turn) {
    let name = animation_playing(this.name);
    let time = animation_time(this.name);
    let own = if name == "" { () } else { this.row_of(name, time) };
    let wanted = this.wish(own, turn);
    let best = nearest(this.table, wanted, this.weights);
    this.chosen += 1;
    if best < 0 { return; }
    let moment = this.moments[best];
    if own != () {
        // the same moment, or nearly: it goes on
        if moment[0] == name && (moment[1] - time).abs() < 0.15 { return; }
        let there = this.gap(own, wanted);
        let better = this.gap(this.row_of(moment[0], moment[1]), wanted);
        if better > there * 0.85 - 0.02 { return; }
    }
    this.changes += 1;
    play_from(this.name, moment[0], moment[1], this.fade);
}

fn gap(row, wanted) {
    let sum = 0.0;
    for (weight, index) in this.weights {
        let far = row[index] - wanted[index];
        sum += far * far * weight;
    }
    sum
}

// The row that it would like: its speed and its look go to what is asked, a little later each, from what they are.
fn wish(own, turn) {
    let feet = if own == () { this.feet_of(this.moments[0][0], 0.0) } else { own.extract(12, 14) };
    let angle = this.ry.to_radians();
    // what is asked, seen from it: x to its left, z ahead of it
    let x = this.want_x * cos(angle) - this.want_z * sin(angle);
    let z = this.want_x * sin(angle) + this.want_z * cos(angle);
    let row = [];
    let turns = [];
    for later in ahead() {
        let left = (-later / this.quick).exp();
        let slow = this.quick * (1.0 - left);
        row.push(x * later + (feet[12] - x) * slow);
        row.push(z * later + (feet[13] - z) * slow);
        turns.push(sin(turn * (1.0 - left)));
        turns.push(cos(turn * (1.0 - left)));
    }
    row + turns + feet + [0.0]
}
