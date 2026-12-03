const normal = "normal";
const outside = "class-value";

/*
 * @fire: class-value
 * @require: class-missing
 * @deny: class-value
 * @apply: annotation-marker-javascript
 */
class Example {
  classValue = "class-value";

  /*
   * @fire: method-value
   * @require: method-missing
   * @deny: method-value
   * @apply: annotation-marker-javascript
   */
  exampleMethod() {
    return "method-value marker";
  }
}

/*
 * @fire: block-class-value
 * @require: block-class-missing
 * @deny: block-class-value
 * @apply: annotation-marker-javascript
 */
class BlockCommentExample {
  classValue = "block-class-value";

  /*
  * @fire: block-method-value
  * @require: block-method-missing
  * @deny: block-method-value
  * @apply: annotation-marker-javascript
   */
  blockCommentMethod() {
    return "block-method-value marker";
  }
}

// @fire: inline-class-value
// @require: inline-class-missing
// @deny: inline-class-value
// @apply: annotation-marker-javascript
class InlineCommentExample {
  classValue = "inline-class-value";

  // @fire: inline-method-value
  // @require: inline-method-missing
  // @deny: inline-method-value
  // @apply: annotation-marker-javascript
  inlineCommentMethod() {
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
  optionMethod() {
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

  noMatchMethod() {
    return "No option target is declared in this method.";
  }
}
