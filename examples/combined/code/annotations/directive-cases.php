<?php

// File-scope directives.
// @fire(info): sample
// @require: missing-at-file-scope
// @deny(regex): /sample-\d+/
$outside = "sample-1";

class AnnotationDirectiveExamples
{
    // Property-scope regex matching.
    // @fire(regex, warning): /sample-\d+/
    public string $label = "sample-42";

    /**
     * A zero-match require check with an explicit severity.
     * @require(info): absent-method-token
     */
    public function absent(): void
    {
        $value = "present";
    }

    /**
     * An explicit zero condition overrides the deny default.
     * @deny(=0): absent-method-token
     */
    public function explicitZero(): void
    {
        $value = "present";
    }

    /**
     * The occurrence range is evaluated across both matches.
     * @fire(1-2): sample
     */
    public function repeated(): void
    {
        $first = "sample";
        $second = "sample";
    }
}