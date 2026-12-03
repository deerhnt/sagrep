normal = "normal"
outside = "ruby-class-value"

# @fire: class-value
# @require: class-missing
# @deny: class-value
# @apply: annotation-marker-ruby
class Example
  class_value = "class-value"

  # @fire: method-value
  # @require: method-missing
  # @deny: method-value
  # @apply: annotation-marker-ruby
  def example_method
    "method-value marker"
  end

  def initialize
    @class_value = class_value
  end
end

# @fire: block-class-value
# @require: block-class-missing
# @deny: block-class-value
# @apply: annotation-marker-ruby
class BlockCommentExample
  class_value = "block-class-value"

  # @fire: block-method-value
  # @require: block-method-missing
  # @deny: block-method-value
  # @apply: annotation-marker-ruby
  def block_comment_method
    "block-method-value marker"
  end
end

# @fire: inline-class-value
# @require: inline-class-missing
# @deny: inline-class-value
# @apply: annotation-marker-ruby
class InlineCommentExample
  class_value = "inline-class-value"

  # @fire: inline-method-value
  # @require: inline-method-missing
  # @deny: inline-method-value
  # @apply: annotation-marker-ruby
  def inline_comment_method
    "inline-method-value marker"
  end
end

# @fire(regex): /RegexMatchTarget/i
# @fire(info): InfoMatchTarget
# @fire(1-2): RangeMatchTarget
# @fire(>=2): BoundMatchTarget
class OptionMatchExample
  values = "RegexMatchTarget InfoMatchTarget RangeMatchTarget BoundMatchTarget BoundMatchTarget"

  # @fire(regex): /MethodRegexMatchTarget/i
  # @fire(info): MethodInfoMatchTarget
  # @fire(1-2): MethodRangeMatchTarget
  # @fire(>=2): MethodBoundMatchTarget
  def option_method
    "MethodRegexMatchTarget MethodInfoMatchTarget MethodRangeMatchTarget MethodBoundMatchTarget MethodBoundMatchTarget"
  end
end

# @fire(regex): /RegexNoMatchTarget/i
# @fire(info): InfoNoMatchTarget
# @fire(1-2): RangeNoMatchTarget
# @fire(>=2): BoundNoMatchTarget
class OptionNoMatchExample
  values = "No option target is declared in this class."

  def no_match_method
    "No option target is declared in this method."
  end
end
