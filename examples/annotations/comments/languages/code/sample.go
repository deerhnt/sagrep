package sample

var normal = "normal"
var outside = "class-value"

/*
 * @fire: class-value
 * @require: class-missing
 * @deny: class-value
 * @apply: annotation-marker-go
 */
type Example struct {
	classValue string
}

/*
 * @fire: method-value
 * @require: method-missing
 * @deny: method-value
 * @apply: annotation-marker-go
 */
func (example Example) ExampleMethod() string {
	return "method-value marker"
}

/*
 * @fire: block-class-value
 * @require: block-class-missing
 * @deny: block-class-value
 * @apply: annotation-marker-go
 */
type BlockCommentExample struct {
	classValue string
}

/*
 * @fire: block-method-value
 * @require: block-method-missing
 * @deny: block-method-value
 * @apply: annotation-marker-go
 */
func (example BlockCommentExample) BlockCommentMethod() string {
	return "block-method-value marker"
}

// @fire: inline-class-value
// @require: inline-class-missing
// @deny: inline-class-value
// @apply: annotation-marker-go
type InlineCommentExample struct {
	classValue string
}

// @fire: inline-method-value
// @require: inline-method-missing
// @deny: inline-method-value
// @apply: annotation-marker-go
func (example InlineCommentExample) InlineCommentMethod() string {
	return "inline-method-value marker"
}

/*
 * @fire(regex): /RegexMatchTarget/i
 * @fire(info): InfoMatchTarget
 * @fire(1-2): RangeMatchTarget
 * @fire(>=2): BoundMatchTarget
 */
type OptionExample struct {
	values string
}

/*
 * @fire(regex): /MethodRegexMatchTarget/i
 * @fire(info): MethodInfoMatchTarget
 * @fire(1-2): MethodRangeMatchTarget
 * @fire(>=2): MethodBoundMatchTarget
 */
func (example OptionExample) OptionMethod() string {
	return "MethodRegexMatchTarget MethodInfoMatchTarget MethodRangeMatchTarget MethodBoundMatchTarget MethodBoundMatchTarget"
}

/*
 * @fire(regex): /RegexNoMatchTarget/i
 * @fire(info): InfoNoMatchTarget
 * @fire(1-2): RangeNoMatchTarget
 * @fire(>=2): BoundNoMatchTarget
 */
type OptionNoMatchExample struct {
	values string
}

func (example OptionNoMatchExample) NoMatchMethod() string {
	return "No option target is declared in this type."
}
