/* @fire: JAVA-CLASS */
class JavaAnnotationSample {
    String classValue = "café € 😀 JAVA-CLASS"; // JAVA-CLASS

    // @fire: JAVA-METHOD
    String match() {
        /* JAVA-METHOD */
        return "café € 😀 JAVA-METHOD";
    }

    String sibling() {
        return "JAVA-METHOD";
    }

    // @fire: JAVA-CONSTRUCTOR
    JavaAnnotationSample() {
        String constructorValue = "JAVA-CONSTRUCTOR";
    }
}

class JavaOther {
    String classValue = "JAVA-CLASS";
}

/* Ordinary block comment before the directive sequence. */
// Consecutive line comment.
/* @fire: JAVA-SEQUENCE-FIRST */
/**
 * @fire: JAVA-SEQUENCE-SECOND
 */
class JavaCommentSequence {
    String first = "JAVA-SEQUENCE-FIRST";
    String second = "JAVA-SEQUENCE-SECOND";
}