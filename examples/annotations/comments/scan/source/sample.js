// @fire: TOKEN
// @require(info): MISSING
// @deny(warning): TOKEN
// @apply: sample-emit
class Example {
    run() {
        emit("TOKEN");
    }
}

// @fire: OUTSIDE
const outside = "OUTSIDE";
