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

/*
 * @fire: block-class-value
 * @require: block-class-missing
 * @deny: block-class-value
 * @apply: annotation-marker-java
 */
class BlockCommentExample {
    String classValue = "block-class-value";

    /*
    * @fire: block-method-value
    * @require: block-method-missing
    * @deny: block-method-value
    * @apply: annotation-marker-java
     */
    String blockCommentMethod() {
        return "block-method-value marker";
    }
}

// @fire: inline-class-value
// @require: inline-class-missing
// @deny: inline-class-value
// @apply: annotation-marker-java
class InlineCommentExample {
    String classValue = "inline-class-value";

    // @fire: inline-method-value
    // @require: inline-method-missing
    // @deny: inline-method-value
    // @apply: annotation-marker-java
    String inlineCommentMethod() {
        return "inline-method-value marker";
    }
}

/*
 * @fire(regex): /RegexMatchTarget/i
 * @fire(info): InfoMatchTarget
 * @fire(1-2): RangeMatchTarget
 * @fire(>=2): BoundMatchTarget
 */
class OptionExample {
    String values = "RegexMatchTarget InfoMatchTarget RangeMatchTarget BoundMatchTarget BoundMatchTarget";

    /*
    * @fire(regex): /MethodRegexMatchTarget/i
    * @fire(info): MethodInfoMatchTarget
    * @fire(1-2): MethodRangeMatchTarget
    * @fire(>=2): MethodBoundMatchTarget
     */
    String optionMethod() {
        return "MethodRegexMatchTarget MethodInfoMatchTarget MethodRangeMatchTarget MethodBoundMatchTarget MethodBoundMatchTarget";
    }
}

/*
 * @fire(regex): /RegexNoMatchTarget/i
 * @fire(info): InfoNoMatchTarget
 * @fire(1-2): RangeNoMatchTarget
 * @fire(>=2): BoundNoMatchTarget
 */
class OptionNoMatchExample {
    String values = "No option target is declared in this class.";

    String noMatchMethod() {
        return "No option target is declared in this method.";
    }
}
