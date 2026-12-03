# @fire: PY-CLASS
class PythonAnnotationSample:
    """PY-CLASS"""
    class_value = "café € 😀 PY-CLASS"  # PY-CLASS

    # @fire: PY-METHOD
    def match(self):
        """PY-METHOD"""
        # PY-METHOD
        return "café € 😀 PY-METHOD # not comment"

    def sibling(self):
        return "PY-METHOD"

value = 0
"""@fire: PY-DIRECTIVE"""
directive_value = "PY-DIRECTIVE"

module_value = 0
# Ordinary comment before the directive sequence.
# @fire: PY-SEQUENCE-FIRST
# Consecutive line comment.
'''@fire: PY-SEQUENCE-SECOND'''
# Comment after the triple-quoted marker.
class PythonCommentSequence:
    first = "PY-SEQUENCE-FIRST"
    second = "PY-SEQUENCE-SECOND"