/*
 * @fire: Outside
 * @require: class-value
 */

class Outside {
    String normal = "normal";
    String outside = "class-value";
}

/*
 * @fire: class-value
 * @require: class-missing
 * @deny: class-value
 * @apply: annotation-marker-java
 */
class Example {
    String classValue = "class-value";

    /*
     * @fire: method-value
     * @require: method-missing
     * @deny: method-value
     * @apply: annotation-marker-java
     */
    String exampleMethod() {
        return "method-value marker";
    }
}
