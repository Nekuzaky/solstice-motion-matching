# Motion matching

A package for Solstice Engine. A model walks, turns, runs and stops without any state or transition to draw: ten
times a second, a script takes the moment of its animations that fits best what is asked of it and how its feet and
its hips move now.

It needs a Solstice Engine that has the functions `bone_in`, `moved_in`, `play_from` and `nearest`: they are newer than
version 0.4.1.

## Install it

**File > Packages…**, paste the address of this repository, then **Add**. From a terminal:

```text
solstice-editor --add-package <project> <address of this repository>#v1.0.0
```

Then open the scene `motion-matching/Walk around` and play. Arrows or WASD walk, Shift runs, and a second body
follows the first one.

## Use it on your model

1. Give the object the script `motion-matching/motion`.
2. In Details, under **Head and body**, tick **Goes with its animation** and **Turns with its animation**.
3. Under **Body**, choose **Character**, so that walls stop it.

The model needs:

- feet that the engine knows: bones called `LeftFoot` and `RightFoot`, `foot_l` and `foot_r`, `mixamorig:LeftFoot`…
- animations that **really go somewhere**: the hips move ahead in the file. Animations that walk in place do not work.
- as many situations as you can: stand, walk, run, and for each one starts, stops, bends, corners and half turns, to
  both sides and on both feet. What no animation shows cannot be done well: the body takes the nearest thing that it has.

Nothing has to be named or cut in a special way. An animation whose last pose is its first one, and that does the same
thing from one end to the other, is taken as one that starts again. The last 0.7 seconds of the others are not taken,
because nobody knows what comes after them.

## Settings

| Setting | What it does |
| --- | --- |
| `keys` | It goes where the arrows, WASD or the left stick say |
| `camera` | The arrows are seen from this camera. Empty: up is always the same side of the scene |
| `follow`, `near`, `run_from` | It goes to this object instead, stops at this distance, and runs when it is farther than that |
| `walk`, `run` | The speeds that it wants. Use those of your animations: it does not play them faster or slower |
| `quick` | In how many seconds it wants to be at its new speed. Smaller answers sooner, with sharper changes |
| `every_so`, `fade` | Seconds between two choices, and seconds that a new pose takes to replace the one before |
| `way_counts`, `look_counts`, `feet_count`, `speed_counts` | What matters in the choice: the way to come, the turn to come, the feet, the speed of the hips |
| `end_counts` | How much it prefers an animation that goes round to one that ends |
| `help_turn` | Degrees in a second that the object may turn by itself, for what no animation turns exactly |
| `leave_out` | Words of the names of animations that it must not take: `dance, punch` |

Another script can lead it, which is how an enemy walks along a way of its own:

```rust
call_on("Guard", "lead", [1.5, 0.0]);   // 1.5 meters each second along x
call_on("Guard", "lead", [0.0, 0.0]);   // stop
```

## How it works

When the game starts, the script reads the animations fifteen times for each second of them, without playing them
(`bone_in`, `moved_in`). Each of these moments becomes a row of 27 numbers: where the body will be and look in 0.2, 0.4
and 0.7 seconds, where both feet are and how fast they go, the speed of the hips, and whether the animation ends. The
rows go in a table (`table_of`).

Then, ten times a second and each time that the wish changes, it writes the row that it would like, asks for the
nearest one (`nearest`), and plays the animation from this moment (`play_from`) if it is clearly better than going on.

Bodies that have the same animations share one table: a crowd reads them once.

## What it brings, measured

The walker of the demo, led by keys, on two ways: the first has a start, corners, a run, half turns and stops (18 s);
the second is forty legs drawn at random (48 s), and no setting was chosen on it. The slide is how fast a foot moves on
the ground while it is down. Measured on Windows, at 60 pictures a second.

| | Slide, first way | Slide, at random | Away from the keys, at random |
| --- | --- | --- | --- |
| This package | 8 cm/s | 16 cm/s | 0.85 m/s |
| An animator that stands, walks and runs at the right speeds | 43 to 47 cm/s | 44 cm/s | 0.5 m/s |
| The automatic animation | 64 cm/s | 78 cm/s | 0.5 m/s |

The last column is the price: a body that takes real steps needs time to turn and to stop, so it does what the keys say
later than one that slides. It is the average gap between the speed that the keys ask and the speed of the body.

A choice takes 0.3 to 0.5 ms, ten times a second for each body, and the 1012 rows of the walker are read in 80 ms, spread
over the first pictures. That was in a build of the engine made for tests, without its optimizations, on a computer
that was busy with other work: a few choices took longer, up to 19 ms. For a crowd, give a longer `every_so` to those
that are far.

## What it cannot do

- **It only knows what the animations show.** A corner that is asked for in the middle of a step, when all the
  animations of corners begin with a foot that lands, still slides: up to half a meter for the worst of the forty legs.
- It does not hold a foot on the ground: it chooses moments whose feet are close, and melts one pose into the next.
- It does not play an animation faster or slower to reach a speed that none of them has.
- `follow` goes straight to its goal, without going around walls. To go around them, find the way with another script and
  use `lead`.
- A wall stops the body, but its legs go on walking until the wish stops.
- No jump, no fall, no climbing, and no choice by the height of the ground.
- Online, the engine sends the name of the animation to the other players, not the moment where it starts: expect them
  to see other steps than yours. This was read in the engine, not tried.
- It was tried with the walker of this package only, on Windows. No recorded animations and no exported game were tried.

## The model of the demo

`models/walker/walker.glb` is written by `source/make_walker.py`, with Python alone: a body of simple shapes and 59
animations. Nothing in it is recorded or comes from someone else. Change the speeds or the turns at the top of
`animations()` and run it again. `source/make_demo.py` writes the scene.

## Licence

MIT: see `LICENSE`.
