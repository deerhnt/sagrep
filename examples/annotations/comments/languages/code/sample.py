normal = "normal"
outside = "class-value"
base_shared_target = "base-shared-target"
override_shared_target = "override-shared-target"

# @fire: class-value
# @require: class-missing
# @deny: class-value
# @apply: annotation-marker-python
class Example:
    class_value = "class-value"

    # @fire: method-value
    # @require: method-missing
    # @deny: method-value
    # @apply: annotation-marker-python
    def example_method(self):
        return "method-value marker"


'''
@fire: block-class-value
@require: block-class-missing
@deny: block-class-value
@apply: annotation-marker-python
'''
class BlockCommentExample:
    class_value = "block-class-value"

    '''
    @fire: block-method-value
    @require: block-method-missing
    @deny: block-method-value
    @apply: annotation-marker-python
    '''
    def block_comment_method(self):
        return "block-method-value marker"


# @fire: inline-class-value
# @require: inline-class-missing
# @deny: inline-class-value
# @apply: annotation-marker-python
class InlineCommentExample:
    class_value = "inline-class-value"

    # @fire: inline-method-value
    # @require: inline-method-missing
    # @deny: inline-method-value
    # @apply: annotation-marker-python
    def inline_comment_method(self):
        return "inline-method-value marker"


# @fire(regex): /RegexMatchTarget/i
# @fire(info): InfoMatchTarget
# @fire(1-2): RangeMatchTarget
# @fire(>=2): BoundMatchTarget
class OptionMatchExample:
    values = "RegexMatchTarget InfoMatchTarget RangeMatchTarget BoundMatchTarget BoundMatchTarget"

    # @fire(regex): /MethodRegexMatchTarget/i
    # @fire(info): MethodInfoMatchTarget
    # @fire(1-2): MethodRangeMatchTarget
    # @fire(>=2): MethodBoundMatchTarget
    def option_method(self):
        return "MethodRegexMatchTarget MethodInfoMatchTarget MethodRangeMatchTarget MethodBoundMatchTarget MethodBoundMatchTarget"


# @fire(regex): /RegexNoMatchTarget/i
# @fire(info): InfoNoMatchTarget
# @fire(1-2): RangeNoMatchTarget
# @fire(>=2): BoundNoMatchTarget
class OptionNoMatchExample:
    values = "No option target is declared in this class."

    def no_match_method(self):
        return "No option target is declared in this method."
