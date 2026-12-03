/* @fire: JS-CLASS */
class JavaScriptAnnotationSample {
    classValue = "café € 😀 JS-CLASS"; // JS-CLASS

    // @fire: JS-METHOD
    inspect() {
        /** JS-METHOD */
        return "café € 😀 JS-METHOD // not comment";
    }

    sibling() {
        return "JS-METHOD";
    }

    nested = {
        run() {
            // @fire: JS-OBJECT-METHOD
            return "JS-OBJECT-METHOD";
        }
    };
    nestedValue = "JS-OBJECT-METHOD";
}

/* @fire: JS-EXPRESSION */
const expression = class {
    value = "JS-EXPRESSION";
};

class JavaScriptOther {
    classValue = "JS-CLASS";
}

/* Ordinary block comment before the directive sequence. */
// Consecutive line comment.
// @fire: JS-SEQUENCE-FIRST
/**
 * @fire: JS-SEQUENCE-SECOND
 */
class JavaScriptCommentSequence {
    first = "JS-SEQUENCE-FIRST";
    second = "JS-SEQUENCE-SECOND";
}