<?php
// @fire: PHP-CLASS
class PhpAnnotationSample {
    public string $classValue = "café € 😀 PHP-CLASS"; // PHP-CLASS

    // @fire: PHP-METHOD
    public function inspect(): string {
        # PHP-METHOD
        /** PHP-METHOD */
        return 'café € 😀 PHP-METHOD // not comment';
    }

    public function sibling(): string {
        return 'PHP-METHOD';
    }
}

class PhpOther {
    public string $classValue = "PHP-CLASS";
}

// @fire: PhpContract
interface PhpContract {
    public function check(): void;
}

// @fire: PHP-TRAIT
trait AnnotationTrait {
    public function value(): string {
        return "PHP-TRAIT";
    }
}

// @fire: PHP-ENUM
enum AnnotationStatus: string {
    case ACTIVE = "PHP-ENUM";
}

/* Ordinary block comment before the directive sequence. */
// Consecutive line comment.
# @fire: PHP-SEQUENCE-FIRST
/**
 * @fire: PHP-SEQUENCE-SECOND
 */
class PhpCommentSequence {
    public string $first = "PHP-SEQUENCE-FIRST";
    public string $second = "PHP-SEQUENCE-SECOND";
}