const normal = "normal";
const outside = "class-value";

/*
 * @fire: class-value
 * @require: class-missing
 * @deny: class-value
 * @apply: annotation-marker-typescript
 */
class Example {
  classValue = "class-value";

  /*
   * @fire: method-value
   * @require: method-missing
   * @deny: method-value
   * @apply: annotation-marker-typescript
   */
  exampleMethod(): string {
    return "method-value marker";
  }
}

// @fire: inline-class-value
// @require: inline-class-missing
// @deny: inline-class-value
// @apply: annotation-marker-typescript
class InlineCommentExample {
  classValue = "inline-class-value";

  // @fire: inline-method-value
  // @require: inline-method-missing
  // @deny: inline-method-value
  // @apply: annotation-marker-typescript
  inlineCommentMethod(): string {
    return "inline-method-value marker";
  }
}

// @fire(regex): /RegexMatchTarget/i
// @fire(info): InfoMatchTarget
// @fire(1-2): RangeMatchTarget
// @fire(>=2): BoundMatchTarget
class OptionMatchExample {
  values = "RegexMatchTarget InfoMatchTarget RangeMatchTarget BoundMatchTarget BoundMatchTarget";

  // @fire(regex): /MethodRegexMatchTarget/i
  // @fire(info): MethodInfoMatchTarget
  // @fire(1-2): MethodRangeMatchTarget
  // @fire(>=2): MethodBoundMatchTarget
  optionMethod(): string {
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
  values = "No option target is declared in this class.";

  noMatchMethod(): string {
    return "No option target is declared in this method.";
  }
}
