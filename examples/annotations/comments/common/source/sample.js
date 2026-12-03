// @fire: TOKEN
// @require(info): MISSING
// @deny(warning): TOKEN
// @apply: sample-emit
class Example {
    /*
     * @fire: method-value
     * @require: method-missing
     * @deny: method-value
     */
    run() {
        emit("TOKEN");

        return "method-value marker";
    }
}

// @fire: OUTSIDE
const outside = "OUTSIDE";
