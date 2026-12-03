<?php
$normal = "normal";
$outside = "class-value";
$baseSharedTarget = 'base-shared-target';
$overrideSharedTarget = 'override-shared-target';

/*
 * @fire: class-value
 * @require: class-missing
 * @deny: class-value
 * @apply: annotation-marker
 */
class Example {
    public string $classValue = "class-value";

    /*
     * @fire: method-value
     * @require: method-missing
     * @deny: method-value
     * @apply: annotation-marker
     */
    public function exampleMethod(): string {
        return "method-value marker";
    }
}

/*
 * @fire: block-class-value
 * @require: block-class-missing
 * @deny: block-class-value
 * @apply: annotation-marker
 */
class BlockCommentExample {
    public string $classValue = "block-class-value";

    /*
    * @fire: block-method-value
    * @require: block-method-missing
    * @deny: block-method-value
    * @apply: annotation-marker
     */
    public function blockCommentMethod(): string {
        return "block-method-value marker";
    }
}

// @fire: inline-class-value
// @require: inline-class-missing
// @deny: inline-class-value
// @apply: annotation-marker
class InlineCommentExample {
    public string $classValue = "inline-class-value";

    // @fire: inline-method-value
    // @require: inline-method-missing
    // @deny: inline-method-value
    // @apply: annotation-marker
    public function inlineCommentMethod(): string {
        return "inline-method-value marker";
    }
}

// @fire(regex): /RegexMatchTarget/i
// @fire(info): InfoMatchTarget
// @fire(1-2): RangeMatchTarget
// @fire(>=2): BoundMatchTarget
class OptionMatchExample {
    public string $values = "RegexMatchTarget InfoMatchTarget RangeMatchTarget BoundMatchTarget BoundMatchTarget";

    // @fire(regex): /MethodRegexMatchTarget/i
    // @fire(info): MethodInfoMatchTarget
    // @fire(1-2): MethodRangeMatchTarget
    // @fire(>=2): MethodBoundMatchTarget
    public function optionMethod(): string {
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
    public string $values = "No option target is declared in this class.";

    public function noMatchMethod(): string {
        return "No option target is declared in this method.";
    }
}
